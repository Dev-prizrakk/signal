"""Локальный набор пар: исходный эталон неизменяем, текущий кадр заменяем."""
import re
from contextlib import suppress
from datetime import datetime
from uuid import uuid4

import cv2
import numpy as np
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from ..services import analyzer, jobs
from ..settings import MAX_IMAGE_BYTES, STORAGE

api = APIRouter(prefix="/api/analyze/current-state")
PAIR_DIR = STORAGE / "check-photos"
PAIR_ID = re.compile(r"pair_[0-9]{2,6}")


def _paths(pair_id):
    if not PAIR_ID.fullmatch(pair_id):
        raise HTTPException(404, "Пара не найдена")
    ref = PAIR_DIR / f"{pair_id}_ref.png"
    cur = PAIR_DIR / f"{pair_id}_cur.png"
    if not ref.is_file() or not cur.is_file():
        raise HTTPException(404, "Пара не найдена")
    latest = PAIR_DIR / f"{pair_id}_latest.png"
    return ref, cur, latest


def _describe(pair_id, ref, cur, latest):
    stamp = latest.stat() if latest.is_file() else None
    return {
        "id": pair_id,
        "title": f"Пара {pair_id.split('_')[1]}",
        "ref_name": ref.name,
        "cur_name": "Обновлённый кадр" if stamp else cur.name,
        "updated_at": datetime.fromtimestamp(stamp.st_mtime).astimezone().isoformat()
        if stamp else None,
        "revision": str(stamp.st_mtime_ns) if stamp else "original",
    }


@api.get("")
def list_pairs():
    pairs = []
    for path in sorted(PAIR_DIR.glob("pair_*_ref.png")):
        pair_id = path.name.removesuffix("_ref.png")
        try:
            pairs.append(_describe(pair_id, *_paths(pair_id)))
        except HTTPException as error:
            if error.status_code != 404:
                raise
    return pairs


@api.get("/{pair_id}/frames/{role}")
def preview(pair_id: str, role: str):
    ref, cur, latest = _paths(pair_id)
    if role not in {"ref", "cur"}:
        raise HTTPException(404, "Кадр не найден")
    path = ref if role == "ref" else latest if latest.is_file() else cur
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store"})


@api.post("/{pair_id}/current")
def update_current(pair_id: str, file: UploadFile = File(...)):
    ref, cur, latest = _paths(pair_id)
    content = file.file.read(MAX_IMAGE_BYTES + 1)
    if not content or len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(422, "Загрузите непустое изображение до 25 МБ")
    try:
        image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:
        image = None
    if image is None:
        raise HTTPException(422, "Не удалось открыть изображение")
    temporary = latest.with_name(f".{latest.stem}-{uuid4().hex}.png")
    try:
        if not cv2.imwrite(str(temporary), image):
            raise HTTPException(500, "Не удалось сохранить кадр")
        temporary.replace(latest)
    finally:
        with suppress(FileNotFoundError):
            temporary.unlink()
    return _describe(pair_id, ref, cur, latest)


@api.post("/{pair_id}/run", status_code=202)
def check_pair(pair_id: str):
    ref_path, cur_path, latest = _paths(pair_id)
    use_latest = latest.is_file()
    ref = cv2.imread(str(ref_path))
    cur = cv2.imread(str(latest if use_latest else cur_path))
    if ref is None or cur is None:
        raise HTTPException(422, "Не удалось открыть один из кадров этой пары")
    title = f"Проверка работы · пара {pair_id.split('_')[1]}"
    current_name = "обновлённый кадр" if use_latest else cur_path.name

    def task():
        return {"analysis_id": analyzer.process_pair(
            ref, cur, source="pair", source_name=f"{title} · {ref_path.name} → {current_name}",
            camera_id=None, demo=True)}

    return jobs.submit(title, task)
