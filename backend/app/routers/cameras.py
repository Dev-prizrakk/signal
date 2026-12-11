"""Камеры: список, поток с поддержкой Range, проверка кадра."""
import os
from pathlib import Path

import cv2
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .. import db
from ..db import storage_url
from ..services import jobs, video
from ..settings import DEMO_VIDEOS, FRAMES_DIR

api = APIRouter(prefix="/api/cameras")


def _camera_dict(row) -> dict:
    data = dict(row)
    data["has_video"] = bool(data["video_path"]) and Path(data["video_path"]).is_file()
    data["ref_frame_url"] = storage_url(data["ref_frame"])
    data["is_demo"] = data["source"] == "demo-video"
    data.pop("video_path", None)
    data.pop("ref_frame", None)
    return data


@api.get("")
def list_cameras() -> list[dict]:
    return [_camera_dict(row) for row in db.query("SELECT * FROM cameras ORDER BY code")]


@api.get("/{camera_id}")
def camera_detail(camera_id: int) -> dict:
    row = db.query_one("SELECT * FROM cameras WHERE id=?", (camera_id,))
    if not row:
        raise HTTPException(404, "Камера не найдена")
    incidents = db.query(
        "SELECT id, title, severity, status, created_at FROM incidents "
        "WHERE camera_id=? ORDER BY created_at DESC LIMIT 10", (camera_id,))
    analyses = db.query(
        "SELECT id, created_at, source_name, mode, status, alerts, warnings, annotated_path "
        "FROM analyses WHERE camera_id=? ORDER BY id DESC LIMIT 10", (camera_id,))
    info = video.video_info(row["video_path"]) if row["video_path"] else None
    return {**_camera_dict(row),
            "video_info": info,
            "incidents": [dict(i) for i in incidents],
            "analyses": [{**dict(a), "annotated_url": storage_url(a["annotated_path"])}
                         for a in analyses]}


@api.get("/{camera_id}/video")
def camera_stream(camera_id: int, request: Request):
    """Отдаёт видеофайл с поддержкой Range (перемотка в <video>)."""
    row = db.query_one("SELECT * FROM cameras WHERE id=?", (camera_id,))
    if not row or not row["video_path"] or not Path(row["video_path"]).is_file():
        raise HTTPException(404, "Видеозапись камеры недоступна")
    path = Path(row["video_path"])
    size = path.stat().st_size
    range_header = request.headers.get("range")

    def chunks(start: int, end: int):
        with path.open("rb") as file:
            file.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                piece = file.read(min(1024 * 1024, remaining))
                if not piece:
                    break
                remaining -= len(piece)
                yield piece

    if range_header:
        unit, _, spec = range_header.partition("=")
        start_s, _, end_s = spec.partition("-")
        start = int(start_s or 0)
        end = int(end_s) if end_s else size - 1
        end = min(end, size - 1)
        return StreamingResponse(
            chunks(start, end), status_code=206,
            headers={"Content-Range": f"bytes {start}-{end}/{size}",
                     "Accept-Ranges": "bytes",
                     "Content-Length": str(end - start + 1)},
            media_type="video/mp4")
    return StreamingResponse(chunks(0, size - 1),
                             headers={"Accept-Ranges": "bytes",
                                      "Content-Length": str(size)},
                             media_type="video/mp4")


class CameraAnalyzeRequest(BaseModel):
    position_sec: float = 0.0


@api.post("/{camera_id}/analyze", status_code=202)
def analyze_frame(camera_id: int, body: CameraAnalyzeRequest) -> dict:
    row = db.query_one("SELECT * FROM cameras WHERE id=?", (camera_id,))
    if not row:
        raise HTTPException(404, "Камера не найдена")
    if not row["video_path"] or not Path(row["video_path"]).is_file():
        raise HTTPException(409, "К камере не подключен источник видео")

    camera = dict(row)

    def task():
        analysis_id = video.analyze_camera_frame(camera, body.position_sec)
        return {"analysis_id": analysis_id}

    job = jobs.submit(
        f"Проверка кадра камеры {row['code']}", task)
    return job


@api.get("/{camera_id}/poster")
def camera_poster(camera_id: int):
    row = db.query_one("SELECT * FROM cameras WHERE id=?", (camera_id,))
    if not row or not row["video_path"] or not Path(row["video_path"]).is_file():
        raise HTTPException(404, "Постер недоступен")
    frame = video.read_frame_at(row["video_path"], 0)
    ok, encoded = cv2.imencode(".jpg", frame)
    if not ok:
        raise HTTPException(500, "Не удалось закодировать постер")
    from fastapi.responses import Response
    return Response(encoded.tobytes(), media_type="image/jpeg")


@api.post("/{camera_id}/confirm-reference")
def confirm_reference(camera_id: int, body: CameraAnalyzeRequest) -> dict:
    """Оператор подтверждает, что кадр соответствует норме.

    Кадр становится новым эталоном камеры для будущих сравнений,
    а все её светофоры помечаются как подтверждённые оператором.
    """
    row = db.query_one("SELECT * FROM cameras WHERE id=?", (camera_id,))
    if not row:
        raise HTTPException(404, "Камера не найдена")
    if not row["video_path"] or not Path(row["video_path"]).is_file():
        raise HTTPException(409, "К камере не подключен источник видео")
    frame = video.read_frame_at(row["video_path"], body.position_sec)
    ref_path = FRAMES_DIR / row["code"] / "ref.jpg"
    ref_path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(ref_path), frame):
        raise HTTPException(500, "Не удалось сохранить эталонный кадр")
    db.execute("UPDATE cameras SET ref_frame=? WHERE id=?", (str(ref_path), camera_id))
    db.execute(
        "UPDATE traffic_lights SET confirmed_normal=1, status='ok' WHERE camera_id=?",
        (camera_id,))
    return {"ok": True, "ref_frame_url": storage_url(str(ref_path)),
            "confirmed_at": db.now()}
