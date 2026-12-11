"""Настройки системы и ручной каталог изображений (storage/inbox)."""
import json
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db
from ..db import get_setting, set_setting
from ..services import analyzer, jobs
from ..settings import INBOX_DIR

logger = logging.getLogger(__name__)
api = APIRouter(prefix="/api")

SETTING_RANGES = {
    "model_conf": (0.05, 0.90),
    "video_sample_sec": (5, 300),
    "video_max_frames": (2, 60),
    "tilt_warn_deg": (2.0, 15.0),
    "tilt_alert_deg": (3.0, 20.0),
}


@api.get("/settings")
def get_settings() -> dict:
    return {key: get_setting(key, default)
            for key, default in {
                "model_conf": 0.25,
                "video_sample_sec": 30,
                "video_max_frames": 10,
                "tilt_warn_deg": 6.0,
                "tilt_alert_deg": 10.0,
            }.items()}


class SettingsUpdate(BaseModel):
    model_conf: float | None = None
    video_sample_sec: int | None = None
    video_max_frames: int | None = None
    tilt_warn_deg: float | None = None
    tilt_alert_deg: float | None = None


@api.put("/settings")
def update_settings(update: SettingsUpdate) -> dict:
    values = update.model_dump(exclude_none=True)
    for key, value in values.items():
        low, high = SETTING_RANGES[key]
        if not low <= value <= high:
            raise HTTPException(422, f"{key}: допустимо от {low} до {high}")
        set_setting(key, value)
    return get_settings()


def _inbox_images() -> list[Path]:
    if not INBOX_DIR.is_dir():
        return []
    from ..settings import IMAGE_SUFFIXES
    return [p for p in sorted(INBOX_DIR.rglob("*"))
            if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES]


@api.get("/catalog")
def catalog_status() -> dict:
    images = _inbox_images()
    pending = 0
    for image in images:
        stat = image.stat()
        row = db.query_one("SELECT mtime FROM catalog_files WHERE path=?",
                           (str(image),))
        if not row or abs(row["mtime"] - stat.st_mtime) > 1:
            pending += 1
    return {"directory": str(INBOX_DIR), "files": len(images),
            "pending": pending}


@api.post("/catalog/scan", status_code=202)
def scan_catalog() -> dict:
    """Индексация storage/inbox: пары *_ref/*_cur сравниваются,
    одиночные изображения проходят обнаружение."""
    from ..cv import pairing as cv_pairing

    images = _inbox_images()
    pairs = []
    try:
        pairs = cv_pairing.pair_files(INBOX_DIR, warn=lambda w: None)
    except ValueError as exc:
        raise HTTPException(422, f"Не удалось прочитать папку: {exc}") from None
    paired = {path for _, ref, cur in pairs for path in (ref, cur)}
    singles = [image for image in images if image not in paired]

    def task():
        for name, ref, cur in pairs:
            _process_if_new(ref, cur, name)
        for image in singles:
            _process_single_if_new(image)
        return {}

    job = jobs.submit("Индексация ручного каталога", task)
    return job


def _is_new(path: Path) -> bool:
    stat = path.stat()
    row = db.query_one("SELECT mtime FROM catalog_files WHERE path=?", (str(path),))
    return not row or abs(row["mtime"] - stat.st_mtime) > 1


def _process_if_new(ref: Path, cur: Path, name: str) -> None:
    import cv2
    if not (_is_new(ref) or _is_new(cur)):
        return
    ref_img, cur_img = cv2.imread(str(ref)), cv2.imread(str(cur))
    if ref_img is None or cur_img is None:
        logger.warning("Каталог: нечитаемая пара %s", name)
        return
    analysis_id = analyzer.process_pair(
        ref_img, cur_img, source="catalog", source_name=name,
        camera_id=None, demo=False)
    for path in (ref, cur):
        db.execute(
            "INSERT INTO catalog_files(path, mtime, analysis_id) VALUES(?,?,?) "
            "ON CONFLICT(path) DO UPDATE SET mtime=excluded.mtime, "
            "analysis_id=excluded.analysis_id",
            (str(path), path.stat().st_mtime, analysis_id))


def _process_single_if_new(image: Path) -> None:
    import cv2
    if not _is_new(image):
        return
    img = cv2.imread(str(image))
    if img is None:
        logger.warning("Каталог: нечитаемый файл %s", image.name)
        return
    analysis_id = analyzer.process_single(
        img, source="catalog", source_name=image.name,
        camera_id=None, demo=False)
    db.execute(
        "INSERT INTO catalog_files(path, mtime, analysis_id) VALUES(?,?,?) "
        "ON CONFLICT(path) DO UPDATE SET mtime=excluded.mtime, "
        "analysis_id=excluded.analysis_id",
        (str(image), image.stat().st_mtime, analysis_id))
