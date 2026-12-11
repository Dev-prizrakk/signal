"""Оркестратор анализа: CV-результаты -> БД, файлы и происшествия.

Здесь связываются три сущности:
  analyses/analysis_lights — что и когда проверялось и с каким вердиктом;
  traffic_lights           — каталог светофоров, привязанный к камере;
  incidents + events       — журнал происшествий с историей статусов.
"""
import json
import logging
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .. import db
from ..settings import PAIRS_DIR
from . import cvengine

logger = logging.getLogger(__name__)

# Классификация изменений (раздел 4 ТЗ). Ключи — коды движка.
DEFECT_TITLES = {
    "removed": "Возможное отсутствие светофора",
    "broken": "Физическая поломка светофора",
    "tilt": "Изменение положения (наклон или смещение)",
    "rotation": "Изменение положения (поворот корпуса)",
    "replaced": "Изменение типа или конфигурации",
    "door_open": "Другие визуальные изменения",
    "added": "Появление дополнительного светофора",
}
VEGETATION_TITLE = "Перекрытие растительностью"
UNKNOWN_TITLE = "Неопределённое отклонение"

STATUS_TITLES = {
    "new": "Новое",
    "review": "На рассмотрении",
    "in_work": "Принято в работу",
    "confirmed": "Подтверждено",
    "rejected": "Отклонено",
    "closed": "Закрыто",
}

# Короткие подписи для разметки кадров. Ключи — коды движка.
OVERLAY_CAPTIONS = {
    "OK": ("В норме", (94, 197, 34)),
    "DETECTED": ("Обнаружен", (246, 130, 59)),
}
DEFECT_CAPTIONS = {
    "removed": "Не работает (отсутствует)",
    "broken": "Не работает (повреждён)",
    "tilt": "Наклонён",
    "rotation": "Развернут",
    "replaced": "Некорректно: изменён корпус",
    "door_open": "Открыта дверца",
    "added": "Новый светофор",
}
OVERLAY_COLORS = {
    "WARNING": (11, 158, 245),
    "ALERT": (68, 68, 239),
    "NOT_FOUND": (148, 163, 184),
}


def overlay_caption(light: dict) -> tuple[str, tuple[int, int, int]]:
    """Подпись и цвет рамки для разметки кадра."""
    status = light.get("status")
    defect = light.get("defect")
    reason = light.get("reason") or ""
    if status == "NOT_FOUND":
        if "растительност" in reason:
            return "Не работает (перекрыт листвой)", OVERLAY_COLORS[status]
        if "транспортом" in reason:
            return "Не виден: перекрыт транспортом", OVERLAY_COLORS[status]
        if "пределах" in reason:
            return "Не виден: вне кадра", OVERLAY_COLORS[status]
        if "тёмная" in reason or "контраст" in reason or "Изображение искажено" in reason:
            return "Не виден: плохое изображение", OVERLAY_COLORS[status]
        return "Не виден", OVERLAY_COLORS[status]
    if defect in DEFECT_CAPTIONS:
        color = OVERLAY_COLORS.get(status, OVERLAY_COLORS["WARNING"])
        return DEFECT_CAPTIONS[defect], color
    if status in OVERLAY_CAPTIONS:
        return OVERLAY_CAPTIONS[status]
    if status == "WARNING":
        return "Требует проверки", OVERLAY_COLORS["WARNING"]
    return status or "—", OVERLAY_COLORS.get(status, (148, 163, 184))


OVERLAY_SHORT_STATUS = {
    "OK": "Норма",
    "WARNING": "Проверка",
    "ALERT": "Тревога",
    "NOT_FOUND": "Не виден",
    "DETECTED": "Найден",
}


@lru_cache(maxsize=8)
def _overlay_font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(
        str(Path(__file__).resolve().parents[2] / "fonts" / "DejaVuSans-Bold.ttf"), size)


def _annotate_frame(image: np.ndarray, lights: list[dict], *, reference: bool) -> np.ndarray:
    canvas = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(canvas)
    width, height = canvas.size
    font = _overlay_font(max(16, min(44, round(width * .021))))
    thickness = max(2, round(width / 650))
    labels = []
    for light in lights:
        box = light.get("ref_box") if reference else light.get("cur_box") or light.get("ref_box")
        if not box:
            continue
        x, y, w, h = box
        x1, y1 = max(0, x), max(0, y)
        x2, y2 = min(width - 1, x + w), min(height - 1, y + h)
        if x1 >= x2 or y1 >= y2:
            continue
        status = light.get("status")
        if reference:
            bgr = (246, 130, 59)
            label = "Эталон"
        else:
            _, bgr = overlay_caption(light)
            label = OVERLAY_SHORT_STATUS.get(status, "Статус")
        color = bgr[::-1]
        stroke = thickness if reference or light.get("cur_box") else max(1, thickness // 2)
        draw.rectangle((x1, y1, x2, y2), outline=color, width=stroke)
        text = f"{light['number']} {label}"
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        pad = max(3, font.size // 6)
        label_width, label_height = right - left + 2 * pad, bottom - top + 2 * pad
        label_x = max(0, min(x1, width - label_width - 1))
        above = max(0, y1 - label_height - 1)
        below = min(max(0, height - label_height - 1), y2 + 1)
        candidates = [
            (label_x, above if y1 >= label_height else below),
            (label_x, below),
            (max(0, x1 - label_width - 3), above),
            (label_x, max(0, above - label_height - 3)),
        ]
        for label_x, label_y in candidates:
            bounds = (label_x, label_y, label_x + label_width, label_y + label_height)
            if all(bounds[2] < left_edge or bounds[0] > right_edge
                   or bounds[3] < top_edge or bounds[1] > bottom_edge
                   for left_edge, top_edge, right_edge, bottom_edge in labels):
                break
        labels.append(bounds)
        draw.rounded_rectangle(
            bounds, radius=pad, fill=(11, 17, 32), outline=color, width=stroke)
        draw.text((label_x + pad - left, label_y + pad - top), text, font=font, fill="white")
    return cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)


def annotate_ref(image: np.ndarray, lights: list[dict]) -> np.ndarray:
    return _annotate_frame(image, lights, reference=True)


def annotate(image: np.ndarray, lights: list[dict]) -> np.ndarray:
    return _annotate_frame(image, lights, reference=False)


def incident_title(defect: str | None, status: str, reason: str) -> str:
    if "растительност" in reason:
        return VEGETATION_TITLE
    if defect in DEFECT_TITLES:
        return DEFECT_TITLES[defect]
    if status == "WARNING":
        return UNKNOWN_TITLE
    return UNKNOWN_TITLE


def _write_image(path: Path, image: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), image):
        raise OSError(f"Не удалось сохранить {path}")


def _center(box) -> tuple[float, float]:
    x, y, w, h = box
    return x + w / 2, y + h / 2


def _match_catalog_light(camera_id: int, ref_box) -> int | None:
    """Ищем светофор этой камеры с близким центром эталонной рамки."""
    stored = json.loads(ref_box or "[]")
    if not stored:
        return None
    cx, cy = _center(stored)
    rows = db.query(
        "SELECT id, ref_box FROM traffic_lights WHERE camera_id=?", (camera_id,))
    best, best_distance = None, None
    for row in rows:
        box = json.loads(row["ref_box"] or "[]")
        if not box:
            continue
        bx, by = _center(box)
        distance = ((bx - cx) ** 2 + (by - cy) ** 2) ** 0.5
        limit = max(24.0, 0.8 * max(box[2], box[3]))
        if distance <= limit and (best_distance is None or distance < best_distance):
            best, best_distance = row["id"], distance
    return best


def _new_analysis(source: str, source_name: str, camera_id: int | None,
                  mode: str, demo: bool) -> int:
    return db.execute(
        "INSERT INTO analyses(created_at, source, source_name, camera_id, status, mode, demo) "
        "VALUES(?,?,?,?,?,?,?)",
        (db.now(), source, source_name, camera_id, "processing", mode, int(demo)))


def _finish_analysis(analysis_id: int, *, status="done", error=None, **counts) -> None:
    fields = ["status", "finished_at", "error"]
    values: list = [status, db.now(), error]
    for key in ("ref_path", "cur_path", "aligned_path", "annotated_path",
                "annotated_ref_path", "alignment",
                "lights_found", "alerts", "warnings", "timings"):
        if key in counts:
            fields.append(key)
            values.append(counts[key])
    sets = ", ".join(f"{name}=?" for name in fields)
    db.execute(f"UPDATE analyses SET {sets} WHERE id=?", (*values, analysis_id))


def _save_pair_images(analysis_id: int, ref: np.ndarray, cur: np.ndarray,
                      aligned: np.ndarray | None) -> dict[str, str]:
    folder = PAIRS_DIR / str(analysis_id)
    _write_image(folder / "ref.jpg", ref)
    _write_image(folder / "cur.jpg", cur)
    if aligned is not None:
        _write_image(folder / "cur_aligned.jpg", aligned)
    return {
        "ref_path": str(folder / "ref.jpg"),
        "cur_path": str(folder / "cur.jpg"),
        "aligned_path": str(folder / "cur_aligned.jpg") if aligned is not None else None,
    }


def _save_crop(path: Path, image: np.ndarray, box: list[int]) -> str | None:
    x, y, w, h = box
    height, width = image.shape[:2]
    pad = max(8, round(max(w, h) * .45))
    x1, y1 = max(0, x - pad), max(0, y - pad)
    x2, y2 = min(width, x + w + pad), min(height, y + h + pad)
    if x1 >= x2 or y1 >= y2:
        return None
    _write_image(path, image[y1:y2, x1:x2])
    return str(path)


def _save_crops(analysis_id: int, ref: np.ndarray | None, cur: np.ndarray | None,
                light: dict) -> None:
    folder = PAIRS_DIR / str(analysis_id) / "crops"
    if ref is not None and light.get("ref_box"):
        light["ref_crop_path"] = _save_crop(
            folder / f"light-{light['id']}-ref.jpg", ref, light["ref_box"])
    if cur is not None and light.get("cur_box"):
        light["crop_path"] = _save_crop(
            folder / f"light-{light['id']}-cur.jpg", cur, light["cur_box"])
    elif cur is not None and light.get("ref_box") and light.get("defect") == "removed":
        light["incident_cur_crop_path"] = _save_crop(
            folder / f"light-{light['id']}-cur.jpg", cur, light["ref_box"])


def _insert_analysis_lights(analysis_id: int, lights: list[dict]) -> None:
    rows = []
    for light in lights:
        rows.append((
            analysis_id, light.get("light_id"), light["number"],
            light.get("kind"), light.get("mount"),
            json.dumps(light["ref_box"]) if light.get("ref_box") is not None else None,
            json.dumps(light["cur_box"]) if light.get("cur_box") is not None else None,
            light["status"], light.get("defect"), light.get("reason"),
            light.get("confidence"), light.get("ref_confidence"),
            light.get("cur_confidence"), json.dumps(light.get("metrics") or {}),
            light.get("crop_path"), light.get("ref_crop_path"),
        ))
    if rows:
        db.executemany(
            "INSERT INTO analysis_lights(analysis_id, light_id, number, kind, mount, "
            "ref_box, cur_box, status, defect, reason, confidence, ref_confidence, "
            "cur_confidence, metrics, crop_path, ref_crop_path) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)


def _update_catalog(analysis_id: int, camera_id: int, lights: list[dict],
                    created_at: str) -> None:
    """Каталог светофоров: создаём новые, обновляем состояния известных."""
    for light in lights:
        if not light.get("ref_box"):
            continue
        light_id = light.get("light_id") or _match_catalog_light(camera_id, json.dumps(light["ref_box"]))
        if light_id is None:
            light_id = db.execute(
                "INSERT INTO traffic_lights(camera_id, kind, mount, ref_box, status, "
                "first_seen_at, last_analyzed_at, last_analysis_id) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (camera_id, light["kind"], light["mount"],
                 json.dumps(light["ref_box"]),
                 _catalog_status(light["status"]), created_at, created_at, analysis_id))
        else:
            db.execute(
                "UPDATE traffic_lights SET kind=?, mount=?, status=?, "
                "last_analyzed_at=?, last_analysis_id=? WHERE id=?",
                (light["kind"], light["mount"], _catalog_status(light["status"]),
                 created_at, analysis_id, light_id))
        light["light_id"] = light_id


def _catalog_status(engine_status: str) -> str:
    return {"OK": "ok", "WARNING": "warning", "ALERT": "alert"}.get(engine_status, "not_found")


def _create_incidents(analysis_id: int, camera_id: int | None, lights: list[dict],
                      demo: bool, created_at: str,
                      ref_path: str, cur_path: str) -> list[int]:
    created = []
    for light in lights:
        status = light["status"]
        defect = light.get("defect")
        reason = light.get("reason") or ""
        vegetation = "растительност" in reason
        if status not in ("WARNING", "ALERT") and not vegetation:
            continue
        # Шумовые NOT_FOUND (транспорт, темнота, границы кадра) не регистрируем.
        if status == "NOT_FOUND" and not vegetation:
            continue
        if light.get("number") is None:
            continue
        title = incident_title(defect, status, reason)
        severity = "alert" if status == "ALERT" else "warning"
        light_id = light.get("light_id")

        current_crop = light.get("crop_path") or light.get("incident_cur_crop_path")
        reference_crop = light.get("ref_crop_path")
        open_row = db.query_one(
            "SELECT id FROM incidents WHERE light_id IS ? AND camera_id IS ? "
            "AND type=? AND status IN ('new','review','in_work') ORDER BY id DESC",
            (light_id, camera_id, title))
        if open_row:
            db.execute(
                "UPDATE incidents SET updated_at=?, ref_image=?, cur_image=?, "
                "ref_crop_image=?, crop_image=? WHERE id=?",
                (created_at, ref_path, cur_path, reference_crop, current_crop, open_row["id"]))
            db.execute(
                "INSERT INTO incident_events(incident_id, at, actor, kind, text) "
                "VALUES(?,?,?,?,?)",
                (open_row["id"], created_at, "Система", "re-detected",
                 "Отклонение обнаружено повторно при новом анализе"))
            continue

        incident_id = db.execute(
            "INSERT INTO incidents(created_at, updated_at, analysis_id, camera_id, "
            "light_id, type, title, description, severity, status, reporter, "
            "ref_image, cur_image, ref_crop_image, crop_image, demo) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (created_at, created_at, analysis_id, camera_id, light_id,
             title, title, f"{reason}. Уверенность обнаружения: "
             f"{(light.get('confidence') or 0):.2f}. Автоматическое предположение "
             "требует проверки оператором.",
             severity, "new", "Система", ref_path, cur_path,
             reference_crop, current_crop, int(demo)))
        db.execute(
            "INSERT INTO incident_events(incident_id, at, actor, kind, new_value, text) "
            "VALUES(?,?,?,?,?,?)",
            (incident_id, created_at, "Система", "created", "new",
             f"Происшествие зарегистрировано автоматически: {reason}"))
        created.append(incident_id)
    return created


def process_pair(ref: np.ndarray, cur: np.ndarray, *, source: str, source_name: str,
                 camera_id: int | None = None, demo: bool = False) -> int:
    """Полный цикл сравнения эталона и текущего кадра. Возвращает analysis_id."""
    created_at = db.now()
    analysis_id = _new_analysis(source, source_name, camera_id, "compare", demo)
    try:
        result = cvengine.analyze_pair(ref, cur)
        payload = result.to_dict()
        paths = _save_pair_images(analysis_id, ref, cur, result.cur_aligned)
        aligned = result.cur_aligned if result.cur_aligned is not None else cur

        lights = []
        alerts = warnings = 0
        for light in payload["lights"]:
            entry = dict(light)
            entry["analysis_id"] = analysis_id
            entry["number"] = light["id"]
            entry["kind"] = light.get("kind")
            entry["mount"] = light.get("mount")
            entry["metrics"] = light.get("metrics") or {}
            _save_crops(analysis_id, ref, aligned, entry)
            if entry["status"] == "ALERT":
                alerts += 1
            elif entry["status"] == "WARNING":
                warnings += 1
            lights.append(entry)

        # «Лишние» светофоры текущего кадра — кандидаты на «появился новый».
        for index, box in enumerate(payload["extra_lights"], len(lights) + 1):
            entry = {
                "analysis_id": analysis_id, "id": index, "number": index,
                "kind": "car", "mount": "unknown",
                "ref_box": None, "cur_box": list(box),
                "status": "WARNING", "defect": "added",
                "reason": "Обнаружен светофор, отсутствующий на эталонном кадре",
                "confidence": 0., "metrics": {},
            }
            _save_crops(analysis_id, ref, aligned, entry)
            warnings += 1
            lights.append(entry)

        if camera_id is not None:
            _update_catalog(analysis_id, camera_id, lights, created_at)
        _insert_analysis_lights(analysis_id, lights)
        annotated_path = str(PAIRS_DIR / str(analysis_id) / "annotated.jpg")
        _write_image(Path(annotated_path), annotate(aligned, lights))
        annotated_ref_path = str(PAIRS_DIR / str(analysis_id) / "annotated_ref.jpg")
        _write_image(Path(annotated_ref_path), annotate_ref(ref, lights))
        _create_incidents(analysis_id, camera_id, lights, demo, created_at,
                          paths["ref_path"], paths["cur_path"])
        _finish_analysis(
            analysis_id, status="done",
            ref_path=paths["ref_path"], cur_path=paths["cur_path"],
            aligned_path=paths["aligned_path"], annotated_path=annotated_path,
            annotated_ref_path=annotated_ref_path,
            alignment=json.dumps(payload["alignment"]),
            lights_found=len(payload["lights"]), alerts=alerts, warnings=warnings,
            timings=json.dumps(payload["timings_ms"]))
    except Exception as exc:
        logger.exception("Анализ пары не удался (source=%s)", source_name)
        _finish_analysis(analysis_id, status="error", error=str(exc))
        raise
    return analysis_id


def process_single(image: np.ndarray, *, source: str, source_name: str,
                   camera_id: int | None = None, demo: bool = False) -> int:
    """Обнаружение светофоров на одном изображении, без сравнения состояний."""
    created_at = db.now()
    analysis_id = _new_analysis(source, source_name, camera_id, "detect", demo)
    try:
        found = cvengine.detect_lights(image)
        folder = PAIRS_DIR / str(analysis_id)
        _write_image(folder / "cur.jpg", image)

        lights = []
        for number, light in enumerate(found, 1):
            entry = {
                "analysis_id": analysis_id, "id": number, "number": number,
                "kind": light.kind, "mount": "unknown",
                "ref_box": None, "cur_box": list(light.box),
                "status": "DETECTED", "defect": None,
                "reason": "Светофор обнаружен (режим без сравнения)",
                "confidence": float(light.confidence), "metrics": {},
            }
            _save_crops(analysis_id, None, image, entry)
            lights.append(entry)

        annotated_path = str(folder / "annotated.jpg")
        _write_image(annotated_path, annotate(image, lights))

        _insert_analysis_lights(analysis_id, lights)
        _finish_analysis(
            analysis_id, status="done",
            cur_path=str(folder / "cur.jpg"), annotated_path=annotated_path,
            lights_found=len(found), alerts=0, warnings=0, timings="{}")
    except Exception as exc:
        logger.exception("Обнаружение не удалось (source=%s)", source_name)
        _finish_analysis(analysis_id, status="error", error=str(exc))
        raise
    return analysis_id
