"""Журнал происшествий: список, карточка, статусы, комментарии."""
from datetime import date
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from .. import db
from ..db import storage_url
from ..services.analyzer import STATUS_TITLES

api = APIRouter(prefix="/api/incidents")


def _row_to_dict(row) -> dict:
    data = dict(row)
    crop = data.get("crop_image")
    if not data.get("ref_crop_image") and crop:
        if crop.endswith("-ref.jpg"):
            data["ref_crop_image"], data["crop_image"] = crop, None
        elif crop.endswith("-cur.jpg"):
            ref_crop = Path(crop.removesuffix("-cur.jpg") + "-ref.jpg")
            if ref_crop.is_file():
                data["ref_crop_image"] = str(ref_crop)
    for key in ("ref_image", "cur_image", "ref_crop_image", "crop_image"):
        data[key] = storage_url(data.get(key))
    data["status_title"] = STATUS_TITLES.get(data["status"], data["status"])
    return data


@api.get("")
def list_incidents(status: str | None = None, camera_id: int | None = None,
                   type: str | None = None, day: date | None = None) -> list[dict]:
    sql = ("SELECT i.*, c.title AS camera_title, c.code AS camera_code, "
           "u.display_name AS assignee_name "
           "FROM incidents i "
           "LEFT JOIN cameras c ON c.id=i.camera_id "
           "LEFT JOIN users u ON u.id=i.assignee_id WHERE 1=1")
    params: list = []
    if status:
        sql += " AND i.status=?"
        params.append(status)
    if camera_id:
        sql += " AND i.camera_id=?"
        params.append(camera_id)
    if type:
        sql += " AND i.type=?"
        params.append(type)
    if day is not None:
        if day > date.today():
            raise HTTPException(422, "Нельзя выбрать будущую дату")
        sql += " AND i.created_at>=? AND i.created_at<?"
        params.extend(db.day_bounds(day))
    sql += " ORDER BY i.created_at DESC, i.id DESC"
    return [_row_to_dict(row) for row in db.query(sql, tuple(params))]


@api.get("/{incident_id}")
def incident_detail(incident_id: int) -> dict:
    row = db.query_one(
        "SELECT i.*, c.title AS camera_title, c.code AS camera_code, "
        "u.display_name AS assignee_name, l.kind AS light_kind, l.ref_box "
        "FROM incidents i "
        "LEFT JOIN cameras c ON c.id=i.camera_id "
        "LEFT JOIN users u ON u.id=i.assignee_id "
        "LEFT JOIN traffic_lights l ON l.id=i.light_id WHERE i.id=?",
        (incident_id,))
    if not row:
        raise HTTPException(404, "Происшествие не найдено")
    events = [dict(e) for e in db.query(
        "SELECT * FROM incident_events WHERE incident_id=? ORDER BY at, id",
        (incident_id,))]
    return {**_row_to_dict(row), "events": events}


class IncidentUpdate(BaseModel):
    status: str | None = None
    assignee_id: int | None = None
    comment: str | None = None


def current_actor(request: Request) -> str:
    login = request.headers.get("X-User-Login", "")
    row = db.query_one("SELECT display_name FROM users WHERE login=?", (login,))
    if row:
        return f"{row['display_name']} ({login})" if row["display_name"] != login else login
    return "Оператор (не авторизован)"


@api.patch("/{incident_id}")
def update_incident(incident_id: int, update: IncidentUpdate, request: Request) -> dict:
    row = db.query_one("SELECT * FROM incidents WHERE id=?", (incident_id,))
    if not row:
        raise HTTPException(404, "Происшествие не найдено")
    actor = current_actor(request)
    events: list[tuple] = []

    if update.status is not None:
        if update.status not in STATUS_TITLES:
            raise HTTPException(422, "Недопустимый статус")
        if update.status != row["status"]:
            db.execute("UPDATE incidents SET status=?, updated_at=? WHERE id=?",
                       (update.status, db.now(), incident_id))
            events.append((incident_id, db.now(), actor, "status", row["status"],
                           update.status,
                           f"Статус изменён: {STATUS_TITLES[row['status']]} → "
                           f"{STATUS_TITLES[update.status]}"))

    if update.assignee_id is not None:
        user = db.query_one("SELECT * FROM users WHERE id=?", (update.assignee_id,))
        if not user:
            raise HTTPException(422, "Пользователь не найден")
        db.execute("UPDATE incidents SET assignee_id=?, updated_at=? WHERE id=?",
                   (update.assignee_id, db.now(), incident_id))
        events.append((incident_id, db.now(), actor, "assignee", row["assignee_id"],
                       update.assignee_id,
                       f"Заявку принял: {user['display_name']} ({user['login']})"))

    if update.comment:
        db.execute("UPDATE incidents SET updated_at=? WHERE id=?",
                   (db.now(), incident_id))
        events.append((incident_id, db.now(), actor, "comment", None, None,
                       update.comment))

    if events:
        db.executemany(
            "INSERT INTO incident_events(incident_id, at, actor, kind, old_value, "
            "new_value, text) VALUES(?,?,?,?,?,?,?)", events)
    return incident_detail(incident_id)
