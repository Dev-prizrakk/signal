from dataclasses import asdict, dataclass, field
from time import perf_counter

import cv2
import numpy as np

from .alignment import Alignment, FAILURE, align, background_mask
from .config import PairConfig
from .detection import detect_frames, moving_boxes, recover_lights, warp_light
from .rules import (UNCONFIRMED_MISSING, adjacent_housing_shifted, assess, calm_down, door_panel_evidence,
                    foreground_occludes, fragment,
                    glare_change, housing_similarity, iou, local_exposure_change, local_sharpness,
                    match, match_relocated, missing, mount_type, new_lights, phase_mask, profile_evidence,
                    replacement_evidence, residual_structure, same_housing_edges,
                    strong_exposure_change, template_change, unchanged, vegetation_cover)


@dataclass
class LightResult:
    id: int
    kind: str
    mount: str
    ref_box: list[int] | None
    cur_box: list[int] | None
    status: str
    defect: str | None
    reason: str
    confidence: float
    metrics: dict[str, float] = field(default_factory=dict)
    ref_confidence: float | None = None
    cur_confidence: float | None = None


@dataclass
class PairResult:
    alignment: Alignment
    lights: list[LightResult]
    extra_lights: list[list[int]]
    timings_ms: dict[str, float]
    cur_aligned: np.ndarray | None = field(default=None, repr=False)

    def to_dict(self):
        return dict(alignment=asdict(self.alignment), lights=[asdict(light) for light in self.lights],
                    extra_lights=self.extra_lights, timings_ms=self.timings_ms)


def analyze_pair(ref_img: np.ndarray, cur_img: np.ndarray, cfg: PairConfig | None = None) -> PairResult:
    start = perf_counter()
    cfg = PairConfig.from_yaml() if cfg is None else cfg
    images = [ref_img, cur_img]
    for image in images:
        if image is None or image.dtype != np.uint8 or not image.size or image.ndim not in (2, 3):
            raise ValueError("Expected nonempty uint8 OpenCV images")
        if image.ndim == 3 and image.shape[2] not in (3, 4):
            raise ValueError("Expected BGR, BGRA or grayscale images")
    images = [cv2.cvtColor(img, cv2.COLOR_GRAY2BGR) if img.ndim == 2 else
              cv2.cvtColor(img, cv2.COLOR_BGRA2BGR) if img.shape[2] == 4 else img for img in images]
    ref_img, cur_img = images
    ref, cur = detect_frames(images, cfg)
    objects = moving_boxes(images, cfg)
    detected = perf_counter()
    ref_gray, cur_gray = [cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) for img in images]
    allowed = [background_mask(img.shape, lights, boxes)
               for img, lights, boxes in zip(images, (ref, cur), objects)]
    alignment, matrix = align(ref_gray, cur_gray, *allowed, cfg)
    aligned_at = perf_counter()
    result = PairResult(alignment, [], [], {})
    mounts = [mount_type(ref_gray, light, cfg) for light in ref]
    if not alignment.ok:
        result.lights = [LightResult(i, light.kind, mount, list(light.box), None,
                                     "NOT_FOUND", None, FAILURE, 0.,
                                     ref_confidence=light.confidence)
                         for i, (light, mount) in enumerate(zip(ref, mounts), 1)]
    else:
        size = ref_gray.shape[::-1]
        result.cur_aligned = cv2.warpPerspective(cur_img, matrix, size)
        registered_gray = cv2.cvtColor(result.cur_aligned, cv2.COLOR_BGR2GRAY)
        visible = cv2.warpPerspective(np.ones(cur_gray.shape, np.uint8), matrix, size,
                                      flags=cv2.INTER_NEAREST)
        exposure = strong_exposure_change(ref_gray, registered_gray, visible, cfg)
        vehicles = [cv2.perspectiveTransform(np.float32([[[x1, y1], [x2, y1], [x2, y2], [x1, y2]]]),
                                             matrix)[0]
                    for x1, y1, x2, y2 in objects[1]]
        current = [warped for light in cur if (warped := warp_light(light, matrix, ref_gray.shape)) is not None]
        matches = match(ref, current, cfg)
        phases = [phase_mask(ref_img, result.cur_aligned, light.box, light.mask) for light in ref]
        stable = {i for i, light in enumerate(ref)
                  if (unchanged(light, ref_gray, registered_gray, cfg, phases[i][0])
                      or (i not in matches and same_housing_edges(
                          light, ref_gray, registered_gray, phases[i][0], cfg)))}
        unfound = [light for i, light in enumerate(ref) if i not in matches and i not in stable]
        if unfound:
            recovered = recover_lights(result.cur_aligned, unfound, cfg)
            for candidate in recovered:
                if all(iou(light, candidate) < .35 for light in current):
                    current.append(candidate)
            matches = match(ref, current, cfg)
        relocated = {} if alignment.camera_moved else match_relocated(
            ref, current, matches, stable, ref_img, result.cur_aligned, cfg,
        )
        matched = set(matches.values()) | set(relocated.values())
        result.extra_lights = [list(light.box) for i, light in enumerate(current) if i not in matched]
        for i, (light, mount) in enumerate(zip(ref, mounts)):
            if i in relocated:
                other = current[relocated[i]]
                shift = float(np.linalg.norm(np.subtract(light.center, other.center)))
                result.lights.append(LightResult(
                    i+1, light.kind, mount, list(light.box), list(other.box), "ALERT", "tilt",
                    "Светофор перенесён на новое место", min(light.confidence, other.confidence),
                    {"shift_px": shift}, ref_confidence=light.confidence, cur_confidence=other.confidence,
                ))
                continue
            other = current[matches[i]] if i in matches else None
            excluded, phase_changed = phases[i]
            if other is None:
                status, defect, reason = missing(light, registered_gray, visible, vehicles, cfg)
                confidence = light.confidence if status == "ALERT" else 0.
                ref_confidence, cur_confidence = light.confidence, None
                metrics = {}
                if defect == "removed" and i not in stable:
                    geometry, similarity = template_change(light, ref_gray, registered_gray, cfg, excluded)
                    if geometry:
                        defect, metrics = geometry, {"template_similarity": similarity}
                        reason = "На совмещённом кадре изменился угол или профиль корпуса"
                        if mount == "hanging":
                            status, reason = "WARNING", "Подвесной светофор может качаться на ветру"
                    elif fragment(light, ref_gray, registered_gray, cfg, excluded):
                        defect, reason = "broken", "Часть корпуса сохранилась, остальная часть не видна"
                    else:
                        metrics = profile_evidence(light, registered_gray, cfg, excluded=excluded)
                        if metrics:
                            defect = "rotation"
                            if mount == "hanging":
                                status, reason = "WARNING", "Подвесной светофор может качаться на ветру"
                            else:
                                status = "ALERT" if metrics["width_ratio"] <= cfg.rotation_alert_ratio else "WARNING"
                                reason = "Виден узкий профиль корпуса на прежнем месте"
                        elif metrics := replacement_evidence(light, ref_gray, registered_gray, cfg):
                            status, defect = "WARNING", "replaced"
                            if metrics["appearance_sim"] < cfg.replace_alert_sim:
                                status = "ALERT"
                            reason = "На месте светофора виден корпус с изменившимся рисунком"
            else:
                status, defect, reason, metrics = assess(light, other, ref_img, result.cur_aligned, mount, cfg)
                confidence = min(light.confidence, other.confidence)
                ref_confidence, cur_confidence = light.confidence, other.confidence
                if (status == "OK" and i not in stable and metrics["appearance_sim"] < .70
                        and fragment(light, ref_gray, registered_gray, cfg, excluded)):
                    status, defect, reason = "ALERT", "broken", "Часть корпуса сохранилась, остальная часть не видна"
            if i in stable and (other is not None or defect is not None):
                status, defect, reason = "OK", None, "Корпус совпадает после совмещения кадров"
                confidence = light.confidence
            if status in {"ALERT", "WARNING"} and defect in {"removed", "broken"}:
                cover = vegetation_cover(ref_img, result.cur_aligned, light.box, cfg.vegetation_texture,
                                         support=light.mask)
                if cover >= cfg.vegetation_fraction:
                    # Near a mount shifted by the camera, exposed background can look like leaf cover.
                    # Let the removal checks below look for surviving edges or a foreground object.
                    shifted_mount = (other is None and alignment.camera_moved
                                     and adjacent_housing_shifted(light, ref, current, matches))
                    if not shifted_mount:
                        status, defect, reason = "WARNING", "vegetation", "Светофор перекрыт растительностью"
                        metrics = {"vegetation_cover": cover}
                        other, cur_confidence, confidence = None, None, 0.
            local_exposure = (phase_changed and defect == "removed"
                              and local_exposure_change(ref_gray, registered_gray, light.box))
            if status == "ALERT" and (exposure or local_exposure or
                                      glare_change(ref_img, result.cur_aligned, light.box, cfg)):
                status, reason = "WARNING", "Освещение или блики заметно различаются, требуется проверка"
            if status == "ALERT" and phase_changed:
                ambiguous = (other is None and defect == "removed"
                             and same_housing_edges(light, ref_gray, registered_gray, excluded, cfg, .55))
                if other is not None and (
                    defect in {"tilt", "rotation", "replaced"}
                    and light.kind == other.kind
                    and metrics["iou"] > .52
                    and metrics["angle_delta_deg"] < cfg.tilt_alert_deg
                    and .78 < metrics["width_ratio"] < 1.26
                    and .75 < metrics["area_ratio"] < 1.35):
                    ambiguous = True
                if other is not None and defect == "tilt" and metrics["area_ratio"] > 1.45:
                    overlap = metrics["iou"]
                    containment = overlap * (1 + metrics["area_ratio"]) / (1 + overlap)
                    ambiguous |= containment > .78 and metrics["angle_delta_deg"] < cfg.tilt_alert_deg
                if ambiguous:
                    status, reason = "WARNING", "Фаза сигнала изменилась, изменение корпуса не подтверждено"
            if (status == "ALERT" and defect == "removed"
                    and foreground_occludes(ref_img, result.cur_aligned, light.box, visible)):
                status, defect, reason = "WARNING", None, UNCONFIRMED_MISSING
                confidence = 0.
            if status in {"ALERT", "WARNING"}:
                similarity, _ = housing_similarity(ref_img, result.cur_aligned, light.box)
                reliability = min(light.confidence, other.confidence) if other else light.confidence
                residual = (residual_structure(ref_gray, registered_gray, light.box)
                            if status == "ALERT" and defect == "removed" else 0.)
                blurred = (residual >= cfg.residual_max
                           and local_sharpness(ref_gray, registered_gray, light.box) < cfg.blur_ratio)
                status, defect, reason = calm_down(status, defect, reason, exposure=exposure,
                                                   phase_changed=phase_changed, confidence=reliability,
                                                   similarity=similarity, cfg=cfg, residual=residual,
                                                   blurred=blurred)
                metrics = {**metrics, "housing_similarity": similarity}
                if status == "OK":
                    confidence = light.confidence
                elif defect is None:
                    other, cur_confidence, confidence = None, None, 0.
            # Housing similarity cannot refute evidence outside the housing.
            if (status == "OK" and other is not None and not exposure and not phase_changed
                    and min(light.confidence, other.confidence) >= cfg.reliable_confidence
                    and metrics["iou"] > .70 and metrics["angle_delta_deg"] < cfg.tilt_warn_deg
                    and not local_exposure_change(ref_gray, registered_gray, light.box)):
                panel = door_panel_evidence(light, other, ref_gray, registered_gray, visible)
                if panel:
                    status, defect = "WARNING", "door_open"
                    reason = "Рядом с корпусом появился выступ, возможна открытая дверца"
                    metrics.update(panel)
            result.lights.append(LightResult(i+1, light.kind, mount, list(light.box),
                                             list(other.box) if other else None, status, defect,
                                             reason, confidence, metrics,
                                             ref_confidence=ref_confidence,
                                             cur_confidence=cur_confidence))
        added = new_lights(current, matched, ref, vehicles, cfg, ref_gray, registered_gray)
        if added:  # a light the reference detector merely missed shows up when searching the reference locally
            seen = [light.center for light in recover_lights(ref_img, added, cfg)]
            added = [light for light in added
                     if not any(abs(cx - light.center[0]) <= max(6, light.box[2] * .6)
                                and abs(cy - light.center[1]) <= max(6, light.box[3] * .6) for cx, cy in seen)]
        for number, light in enumerate(added, len(ref) + 1):
            result.lights.append(LightResult(number, light.kind, "unknown", None, list(light.box), "WARNING", "added",
                                             "Появился новый светофор, которого нет на эталоне", light.confidence,
                                             cur_confidence=light.confidence))
    end = perf_counter()
    result.timings_ms = dict(detection=(detected-start)*1000, alignment=(aligned_at-detected)*1000,
                             comparison=(end-aligned_at)*1000, total=(end-start)*1000)
    return result
