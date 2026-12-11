"""Раздел «Анализ»: загрузка изображений, пар и видео.

Тяжёлые расчёты всегда уходят в фоновое задание; ответ содержит
job_id для опроса статуса и analysis_id для просмотра результата.
"""
import logging
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from .. import db
from ..services import analyzer, jobs, video
from ..settings import (IMAGE_SUFFIXES, MAX_IMAGE_BYTES, MAX_VIDEO_BYTES,
                        UPLOAD_IMAGES, UPLOAD_VIDEOS, VIDEO_SUFFIXES)

logger = logging.getLogger(__name__)
api = APIRouter(prefix="/api/analyze")


def _save_upload_image(content: bytes, name: str) -> np.ndarray:
    if not content:
        raise HTTPException(422, "Пустой файл")
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(
            422, f"Изображение больше {MAX_IMAGE_BYTES // 1024 // 1024} МБ")
    image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(422, "Файл не является читаемым изображением")
    UPLOAD_IMAGES.mkdir(parents=True, exist_ok=True)
    safe = Path(name).name or "upload.jpg"
    (UPLOAD_IMAGES / f"{db.now().replace(':', '').replace('-', '')}-{safe}") \
        .write_bytes(content)
    return image


def _camera_demo(camera_id: int | None) -> bool:
    if camera_id is None:
        return False
    row = db.query_one("SELECT source FROM cameras WHERE id=?", (camera_id,))
    return bool(row and row["source"] == "demo-video")


@api.post("/image", status_code=202)
def analyze_image(file: UploadFile = File(...),
                  camera_id: int | None = Form(None)) -> dict:
    content = file.file.read(MAX_IMAGE_BYTES + 1)
    image = _save_upload_image(content, file.filename or "image")
    demo = _camera_demo(camera_id)

    def task():
        return {"analysis_id": analyzer.process_single(
            image, source="image",
            source_name=Path(file.filename or "image").name,
            camera_id=camera_id, demo=demo)}

    job = jobs.submit(f"Обнаружение светофоров: {file.filename}", task)
    return job


@api.post("/pair", status_code=202)
def analyze_pair(ref: UploadFile = File(...), cur: UploadFile = File(...),
                 camera_id: int | None = Form(None)) -> dict:
    ref_img = _save_upload_image(ref.file.read(MAX_IMAGE_BYTES + 1), ref.filename or "ref")
    cur_img = _save_upload_image(cur.file.read(MAX_IMAGE_BYTES + 1), cur.filename or "cur")
    demo = _camera_demo(camera_id)
    name = f"{Path(ref.filename or 'ref').name} → {Path(cur.filename or 'cur').name}"

    def task():
        return {"analysis_id": analyzer.process_pair(
            ref_img, cur_img, source="pair",
            source_name=name, camera_id=camera_id, demo=demo)}

    job = jobs.submit(f"Сравнение пары: {name}", task)
    return job


@api.post("/video", status_code=202)
def analyze_video(file: UploadFile = File(...),
                  camera_id: int | None = Form(None)) -> dict:
    name = Path(file.filename or "video").name
    suffix = Path(name).suffix.lower()
    if suffix and suffix not in VIDEO_SUFFIXES:
        raise HTTPException(422, f"Формат {suffix} не поддерживается")
    content = file.file.read(MAX_VIDEO_BYTES + 1)
    if not content:
        raise HTTPException(422, "Пустой файл")
    if len(content) > MAX_VIDEO_BYTES:
        raise HTTPException(422, "Файл больше 2 ГБ")
    path = UPLOAD_VIDEOS / f"{db.now().replace(':', '').replace('-', '')}-{name}"
    path.write_bytes(content)
    demo = _camera_demo(camera_id)

    def task():
        analysis_id = video.process_video(
            path, source_name=name, camera_id=camera_id, demo=demo)
        return {"analysis_id": analysis_id}

    job = jobs.submit(f"Обработка видео: {name}", task)
    return job


class DemoPairRequest(BaseModel):
    pair_id: str


DEMO_PAIRS = {
    "edited-fault": ("edited-fault_ref.jpg", "edited-fault_cur.jpg",
                     "Пример: поломка смоделирована на кадре"),
    "possible-removal": ("05682adf_possible-removal_ref.jpg",
                         "05682adf_possible-removal_cur.jpg",
                         "Пример: возможный демонтаж"),
    "camera-shift": ("00819_1_camera-shift_ref.jpg",
                     "00819_1_camera-shift_cur.jpg",
                     "Пример: смещение камеры"),
    "day-night": ("00254_1_day-night_ref.jpg", "00254_1_day-night_cur.jpg",
                  "Пример: день и ночь"),
}


@api.get("/demos")
def list_demos() -> list[dict]:
    from ..settings import ROOT
    source = ROOT / "task-source/example work/Hackathon/sample-pairs"
    return [{"id": key, "name": title, "has_files":
             (source / ref).is_file() and (source / cur).is_file()}
            for key, (ref, cur, title) in DEMO_PAIRS.items()]


@api.post("/demos/{pair_id}", status_code=202)
def analyze_demo(pair_id: str) -> dict:
    from ..settings import ROOT
    if pair_id not in DEMO_PAIRS:
        raise HTTPException(404, "Пример не найден")
    ref_name, cur_name, title = DEMO_PAIRS[pair_id]
    source = ROOT / "task-source/example work/Hackathon/sample-pairs"
    ref = cv2.imread(str(source / ref_name))
    cur = cv2.imread(str(source / cur_name))
    if ref is None or cur is None:
        raise HTTPException(404, "Файлы примера недоступны")

    def task():
        return {"analysis_id": analyzer.process_pair(
            ref, cur, source="pair",
            source_name=f"{title} · {ref_name} → {cur_name}",
            camera_id=None, demo=True)}

    job = jobs.submit(f"Демонстрационная пара: {title}", task)
    return job
