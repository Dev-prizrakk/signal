"""Сводка для приветственной страницы."""
from datetime import date

from fastapi import APIRouter, HTTPException

from .. import db
from ..db import storage_url

api = APIRouter(prefix="/api")


@api.get("/overview")
def overview() -> dict:
    incidents = {
        "total": db.query_one("SELECT COUNT(*) c FROM incidents")["c"],
        "new": db.query_one("SELECT COUNT(*) c FROM incidents WHERE status='new'")["c"],
        "in_work": db.query_one(
            "SELECT COUNT(*) c FROM incidents WHERE status IN ('review','in_work')")["c"],
        "confirmed": db.query_one(
            "SELECT COUNT(*) c FROM incidents WHERE status='confirmed'")["c"],
    }
    cameras = {
        "total": db.query_one("SELECT COUNT(*) c FROM cameras")["c"],
        "online": db.query_one(
            "SELECT COUNT(*) c FROM cameras WHERE status='online'")["c"],
    }
    lights = {
        "total": db.query_one("SELECT COUNT(*) c FROM traffic_lights")["c"],
        "ok": db.query_one(
            "SELECT COUNT(*) c FROM traffic_lights WHERE status='ok'")["c"],
        "warning": db.query_one(
            "SELECT COUNT(*) c FROM traffic_lights WHERE status='warning'")["c"],
        "alert": db.query_one(
            "SELECT COUNT(*) c FROM traffic_lights WHERE status='alert'")["c"],
    }
    analyses = {
        "total": db.query_one("SELECT COUNT(*) c FROM analyses")["c"],
        "today": db.query_one(
            "SELECT COUNT(*) c FROM analyses WHERE date(created_at)=date('now','localtime')")["c"],
    }
    recent = db.query(
        "SELECT i.id, i.title, i.severity, i.status, i.created_at, i.demo, "
        "c.title AS camera_title "
        "FROM incidents i LEFT JOIN cameras c ON c.id=i.camera_id "
        "ORDER BY i.created_at DESC, i.id DESC LIMIT 5")
    last_light = db.query_one(
        "SELECT l.id, l.kind, l.status, l.last_analyzed_at, c.code "
        "FROM traffic_lights l LEFT JOIN cameras c ON c.id=l.camera_id "
        "ORDER BY l.last_analyzed_at DESC LIMIT 1")
    return {
        "incidents": incidents, "cameras": cameras, "lights": lights,
        "analyses": analyses,
        "recent_incidents": [dict(row) for row in recent],
        "last_light": dict(last_light) if last_light else None,
    }


@api.get("/overview/day")
def daily_overview(day: date) -> dict:
    if day > date.today():
        raise HTTPException(422, "Можно выбрать только сегодняшний или прошедший день")
    bounds = db.day_bounds(day)
    return {
        "day": day.isoformat(),
        "incidents": db.query_one(
            "SELECT COUNT(*) c FROM incidents WHERE created_at>=? AND created_at<?",
            bounds,
        )["c"],
        "analyses": db.query_one(
            "SELECT COUNT(*) c FROM analyses WHERE created_at>=? AND created_at<?",
            bounds,
        )["c"],
    }


@api.get("/users")
def users() -> list[dict]:
    return [dict(row) for row in db.query(
        "SELECT id, login, display_name, role, is_test FROM users ORDER BY id")]


@api.get("/model")
def model_info() -> dict:
    """Проверяемые сведения о модели. Без выдуманных метрик."""
    import ultralytics

    from ..settings import ROOT, WEIGHTS_DIR
    from ..db import get_setting
    from ..services.cvengine import pair_config

    cfg = pair_config(get_setting("model_conf"))
    segment = ROOT / cfg.segment_weights
    moving = WEIGHTS_DIR / "yolo11n.pt"
    classes = {"0": "транспортный светофор", "1": "пешеходный светофор"}
    return {
        "engine": "Ultralytics YOLO (сегментация)",
        "ultralytics_version": ultralytics.__version__,
        "segment_weights": str(segment.relative_to(ROOT)),
        "segment_size_mb": round(segment.stat().st_size / 1e6, 1),
        "segment_classes": classes,
        "moving_weights": str(moving.relative_to(ROOT)),
        "moving_classes": "COCO (транспорт и пешеходы для исключения фона)",
        "device": "CPU",
        "imgsz": cfg.imgsz,
        "conf_threshold": cfg.conf,
        "source": "task-source/, модель предоставлена заказчиком",
        "notes": [
            "Модель обнаруживает и сегментирует светофоры; классификация неисправностей "
            "выполняется отдельным алгоритмом сравнения кадров, а не нейросетью.",
            "Метрики точности модели не проверялись в рамках проекта и не приводятся.",
        ],
    }
