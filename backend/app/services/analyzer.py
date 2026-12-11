"""Оркестратор анализа: CV-результаты -> БД, файлы и происшествия.

Здесь связываются три сущности:
  analyses/analysis_lights — что и когда проверялось и с каким вердиктом;
  traffic_lights           — каталог светофоров, привязанный к камере;
  incidents + events       — журнал происшествий с историей статусов.
"""
import json
import logging
from pathlib import Path

import cv2
import numpy as np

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


def annotate_ref(image: np.ndarray, lights: list[dict]) -> np.ndarray:
    """Разметка эталонного кадра: исходные детекции движка с номерами.

    Показывает, как нейросеть видит эталон: рамка, тип светофора
    и уверенность обнаружения на этом кадре.
    """
    canvas = image.copy()
    height, width = canvas.shape[:2]
    scale = max(0.45, min(0.8, width / 1600.))
    thickness = max(1, round(scale * 3))
    color = (246, 130, 59)  # синий акцент
    for light in lights:
        box = light.get("ref_box")
        if not box:
            continue
        kind = {"car": "транспортный", "pedestrian": "пешеходный"}.get(light.get("kind"), "")
        caption = f"{light['number']} {kind}"
        if light.get("ref_confidence") is not None:
            caption += f" {light['ref_confidence']:.2f}"
        x, y, w, h = box
        x, y = max(0, x), max(0, y)
        w, h = min(w, width - x), min(h, height - y)
        if w <= 0 or h <= 0:
            continue
        cv2.rectangle(canvas, (x, y), (x + w, y + h), color, thickness)
        (tw, th), _ = cv2.getTextSize(caption, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
        top = y - th - 8
        if top < 0:
            top = 0
        cv2.rectangle(canvas, (x, top), (x + tw + 8, top + th + 8), color, -1)
        cv2.putText(canvas, caption, (x + 4, top + th + 3), cv2.FONT_HERSHEY_SIMPLEX,
                    scale, (11, 17, 32), 1, cv2.LINE_AA)
    return canvas


def annotate(image: np.ndarray, lights: list[dict]) -> np.ndarray:
    """Разметка кадра: рамка светофора и подпись его состояния.

    Для светофоров, пропавших с текущего кадра, рамка рисуется по
    эталонному положению (последнее известное место).
    """
    canvas = image.copy()
    height, width = canvas.shape[:2]
    scale = max(0.45, min(0.8, width / 1600.))
    thickness = max(1, round(scale * 3))
    for light in lights:
        box = light.get("cur_box") or light.get("ref_box")
        if not box:
            continue
        caption, color = overlay_caption(light)
        caption = f"{light['number']} · {caption}"
        if light.get("cur_confidence") is not None and light.get("cur_box"):
            caption += f" {light['cur_confidence']:.2f}"
        x, y, w, h = box
        x, y = max(0, x), max(0, y)
        w, h = min(w, width - x), min(h, height - y)
        if w <= 0 or h <= 0:
            continue
        lost = light.get("cur_box") is None
        cv2.rectangle(canvas, (x, y), (x + w, y + h), color, max(1, thickness // 2) if lost else thickness)
        (tw, th), _ = cv2.getTextSize(caption, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
        top = y - th - 8
        if top < 0:
            top = 0
        cv2.rectangle(canvas, (x, top), (x + tw + 8, top + th + 8), color, -1)
        cv2.putText(canvas, caption, (x + 4, top + th + 3), cv2.FONT_HERSHEY_SIMPLEX,
                    scale, (11, 17, 32), 1, cv2.LINE_AA)
    return canvas

OPEN_STATUSES = ("new", "review", "in_work")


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


def _save_crops(analysis_id: int, ref: np.ndarray, cur: np.ndarray | None,
                light: dict) -> None:
    folder = PAIRS_DIR / str(analysis_id) / "crops"
    if light.get("ref_box"):
        x, y, w, h = light["ref_box"]
        _write_image(folder / f"light-{light['id']}-ref.jpg", ref[y:y+h, x:x+w])
        light["ref_crop_path"] = str(folder / f"light-{light['id']}-ref.jpg")
    if cur is not None and light.get("cur_box"):
        x, y, w, h = light["cur_box"]
        _write_image(folder / f"light-{light['id']}-cur.jpg", cur[y:y+h, x:x+w])
        light["crop_path"] = str(folder / f"light-{light['id']}-cur.jpg")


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

        open_row = db.query_one(
            "SELECT id FROM incidents WHERE light_id IS ? AND camera_id IS ? "
            "AND type=? AND status IN ('new','review','in_work') ORDER BY id DESC",
            (light_id, camera_id, title))
        if open_row:
            db.execute(
                "UPDATE incidents SET updated_at=?, cur_image=?, crop_image=? WHERE id=?",
                (created_at, cur_path, light.get("crop_path"), open_row["id"]))
            db.execute(
                "INSERT INTO incident_events(incident_id, at, actor, kind, text) "
                "VALUES(?,?,?,?,?)",
                (open_row["id"], created_at, "Система", "re-detected",
                 "Отклонение обнаружено повторно при новом анализе"))
            continue

        incident_id = db.execute(
            "INSERT INTO incidents(created_at, updated_at, analysis_id, camera_id, "
            "light_id, type, title, description, severity, status, reporter, "
            "ref_image, cur_image, crop_image, demo) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (created_at, created_at, analysis_id, camera_id, light_id,
             title, title, f"{reason}. Уверенность обнаружения: "
             f"{(light.get('confidence') or 0):.2f}. Автоматическое предположение "
             "требует проверки оператором.",
             severity, "new", "Система", ref_path, cur_path,
             light.get("crop_path") or light.get("ref_crop_path"), int(demo)))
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
            _save_crops(analysis_id, ref, cur, entry)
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
            _save_crops(analysis_id, ref, cur, entry)
            warnings += 1
            lights.append(entry)

        annotated_path = str(PAIRS_DIR / str(analysis_id) / "annotated.jpg")
        _write_image(Path(annotated_path), annotate(cur, lights))

        if camera_id is not None:
            _update_catalog(analysis_id, camera_id, lights, created_at)
        _insert_analysis_lights(analysis_id, lights)
        annotated_path = str(PAIRS_DIR / str(analysis_id) / "annotated.jpg")
        _write_image(Path(annotated_path), annotate(cur, lights))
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
