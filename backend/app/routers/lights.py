"""Каталог обнаруженных светофоров и история проверок."""
from datetime import date

from fastapi import APIRouter, HTTPException

from .. import db
from ..db import storage_url

api = APIRouter(prefix="/api")


@api.get("/lights")
def list_lights() -> list[dict]:
    rows = db.query(
        "SELECT l.*, c.title AS camera_title, c.code AS camera_code, "
        "c.source AS camera_source FROM traffic_lights l "
        "LEFT JOIN cameras c ON c.id=l.camera_id "
        "ORDER BY l.last_analyzed_at DESC, l.id")
    result = []
    for row in rows:
        data = dict(row)
        latest = db.query_one(
            "SELECT crop_path, ref_crop_path, status, defect, reason, confidence "
            "FROM analysis_lights WHERE light_id=? ORDER BY id DESC LIMIT 1",
            (row["id"],))
        data["last_crop_url"] = storage_url(latest["crop_path"]) if latest else None
        data["ref_crop_url"] = storage_url(latest["ref_crop_path"]) if latest else None
        data["last_reason"] = latest["reason"] if latest else None
        result.append(data)
    return result


@api.get("/lights/{light_id}")
def light_detail(light_id: int) -> dict:
    row = db.query_one(
        "SELECT l.*, c.title AS camera_title, c.code AS camera_code "
        "FROM traffic_lights l LEFT JOIN cameras c ON c.id=l.camera_id "
        "WHERE l.id=?", (light_id,))
    if not row:
        raise HTTPException(404, "Светофор не найден")
    history = db.query(
        "SELECT a.created_at, a.source, a.source_name, al.status, al.defect, "
        "al.reason, al.confidence, al.crop_path, al.ref_crop_path "
        "FROM analysis_lights al JOIN analyses a ON a.id=al.analysis_id "
        "WHERE al.light_id=? ORDER BY a.id DESC", (light_id,))
    incidents = db.query(
        "SELECT id, title, severity, status, created_at FROM incidents "
        "WHERE light_id=? ORDER BY created_at DESC", (light_id,))
    return {**dict(row),
            "last_crop_url": storage_url(history[0]["crop_path"]) if history else None,
            "ref_crop_url": storage_url(history[0]["ref_crop_path"]) if history else None,
            "history": [{**dict(h), "crop_url": storage_url(h["crop_path"]),
                         "ref_crop_url": storage_url(h["ref_crop_path"])}
                        for h in history],
            "incidents": [dict(i) for i in incidents]}


@api.post("/lights/{light_id}/confirm")
def confirm_light(light_id: int) -> dict:
    """Оператор подтверждает: текущее состояние светофора — норма."""
    row = db.query_one("SELECT * FROM traffic_lights WHERE id=?", (light_id,))
    if not row:
        raise HTTPException(404, "Светофор не найден")
    db.execute("UPDATE traffic_lights SET confirmed_normal=1, status='ok' WHERE id=?",
               (light_id,))
    return {"ok": True}


@api.get("/analyses")
def list_analyses(limit: int = 100, day: date | None = None) -> list[dict]:
    sql = ("SELECT a.*, c.title AS camera_title, c.code AS camera_code "
           "FROM analyses a LEFT JOIN cameras c ON c.id=a.camera_id")
    params = ()
    if day is not None:
        if day > date.today():
            raise HTTPException(422, "Нельзя выбрать будущую дату")
        sql += " WHERE a.created_at>=? AND a.created_at<?"
        params = db.day_bounds(day)
    rows = db.query(sql + " ORDER BY a.id DESC LIMIT ?",
                    (*params, max(1, min(limit, 500))))
    return [{**dict(row), "ref_url": storage_url(row["ref_path"]),
             "cur_url": storage_url(row["cur_path"]),
             "aligned_url": storage_url(row["aligned_path"]),
             "annotated_url": storage_url(row["annotated_path"]),
             "annotated_ref_url": storage_url(row["annotated_ref_path"])}
            for row in rows]


@api.get("/analyses/{analysis_id}")
def analysis_detail(analysis_id: int) -> dict:
    row = db.query_one(
        "SELECT a.*, c.title AS camera_title, c.code AS camera_code "
        "FROM analyses a LEFT JOIN cameras c ON c.id=a.camera_id WHERE a.id=?",
        (analysis_id,))
    if not row:
        raise HTTPException(404, "Проверка не найдена")
    lights = db.query(
        "SELECT * FROM analysis_lights WHERE analysis_id=? ORDER BY number",
        (analysis_id,))
    return {**dict(row),
            "ref_url": storage_url(row["ref_path"]),
            "cur_url": storage_url(row["cur_path"]),
            "aligned_url": storage_url(row["aligned_path"]),
            "annotated_url": storage_url(row["annotated_path"]),
            "annotated_ref_url": storage_url(row["annotated_ref_path"]),
            "alignment": _json_or_none(row["alignment"]),
            "lights": [{**dict(light),
                        "crop_url": storage_url(light["crop_path"]),
                        "ref_crop_url": storage_url(light["ref_crop_path"]),
                        "ref_box": _json_or_none(light["ref_box"]),
                        "cur_box": _json_or_none(light["cur_box"]),
                        "metrics": _json_or_none(light["metrics"])}
                       for light in lights]}


def _json_or_none(value):
    import json
    if not value:
        return None
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None
