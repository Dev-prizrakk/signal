"""Обработка видеозаписей и кадров демонстрационных камер.

Видео не анализируется покадрово: из записи с заданным интервалом
берутся кадры, первый становится эталоном записи, остальные
сравниваются с ним движком app.cv.
"""
import logging
from pathlib import Path

import cv2
import numpy as np

from .. import db
from ..settings import FRAMES_DIR, UPLOAD_VIDEOS
from . import analyzer

logger = logging.getLogger(__name__)


def read_frame_at(video_path: str | Path, position_sec: float) -> np.ndarray:
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise ValueError(f"Не удалось открыть видео: {video_path}")
    try:
        capture.set(cv2.CAP_PROP_POS_MSEC, position_sec * 1000)
        ok, frame = capture.read()
        if not ok or frame is None:
            raise ValueError(f"Кадр на позиции {position_sec:.0f} с недоступен")
        return frame
    finally:
        capture.release()


def video_info(video_path: str | Path) -> dict:
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise ValueError(f"Не удалось открыть видео: {video_path}")
    try:
        fps = capture.get(cv2.CAP_PROP_FPS) or 25.
        frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        return {"fps": fps, "frames": frames, "width": width, "height": height,
                "duration_sec": frames / fps if fps else 0.}
    finally:
        capture.release()


def _sample_positions(duration: float, interval: float, limit: int) -> list[float]:
    positions = [0.0]
    step = max(interval, 1.0)
    position = step
    while duration <= 0 or position < duration:
        positions.append(position)
        position += step
        if len(positions) >= limit:
            break
    return positions


def process_video(video_path: Path, *, source_name: str, camera_id: int | None,
                  demo: bool, progress=None) -> int:
    """Сравнение состояний светофоров внутри видеозаписи.

    Первый выбранный кадр — эталон записи, остальные сверяются с ним.
    Возвращает analysis_id сводной проверки.
    """
    interval = float(db.get_setting("video_sample_sec", 30))
    limit = int(db.get_setting("video_max_frames", 10))
    info = video_info(video_path)
    positions = _sample_positions(info["duration_sec"], interval, limit)

    created_at = db.now()
    summary_id = db.execute(
        "INSERT INTO analyses(created_at, source, source_name, camera_id, status, mode, demo) "
        "VALUES(?,?,?,?,?,?,?)",
        (created_at, "video", source_name, camera_id, "processing", "compare", int(demo)))

    ref: np.ndarray | None = None
    alerts = warnings = frames_done = 0
    frame_paths: list[str] = []
    try:
        for index, position in enumerate(positions):
            frame = read_frame_at(video_path, position)
            if index == 0:
                ref = frame
                folder = FRAMES_DIR / f"video-{summary_id}"
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / "ref.jpg"
                cv2.imwrite(str(path), ref)
                frame_paths.append(str(path))
                frames_done += 1
                continue

            analysis_id = analyzer.process_pair(
                ref, frame, source="video",
                source_name=f"{source_name} · кадр {position:.0f} с",
                camera_id=camera_id, demo=demo)
            row = db.query_one(
                "SELECT alerts, warnings, cur_path FROM analyses WHERE id=?",
                (analysis_id,))
            alerts += row["alerts"]
            warnings += row["warnings"]
            if row["cur_path"]:
                frame_paths.append(row["cur_path"])
            frames_done += 1
            if progress:
                progress(frames_done)

        db.execute(
            "UPDATE analyses SET status='done', finished_at=?, ref_path=?, "
            "lights_found=?, alerts=?, warnings=?, timings=? WHERE id=?",
            (db.now(), frame_paths[0] if frame_paths else None, 0, alerts, warnings,
             "{}", summary_id))
    except Exception as exc:
        logger.exception("Обработка видео не удалась: %s", source_name)
        db.execute("UPDATE analyses SET status='error', finished_at=?, error=? "
                   "WHERE id=?", (db.now(), str(exc), summary_id))
        raise
    return summary_id


def save_upload(video_bytes: bytes, name: str) -> Path:
    UPLOAD_VIDEOS.mkdir(parents=True, exist_ok=True)
    path = UPLOAD_VIDEOS / f"{db.now().replace(':', '').replace('-', '')}-{name}"
    path.write_bytes(video_bytes)
    return path


def analyze_camera_frame(camera: dict, position_sec: float,
                         *, source="camera", demo=True) -> int:
    """Проверка кадра камеры: сравнение с сохранённым эталонным кадром.

    Если у камеры ещё нет эталона, указанный кадр становится эталоном
    (режим обнаружения), иначе запускается сравнение состояний.
    """
    frame = read_frame_at(camera["video_path"], position_sec)
    folder = FRAMES_DIR / camera["code"]
    folder.mkdir(parents=True, exist_ok=True)
    ref_path = camera["ref_frame"]
    if not ref_path:
        ref_path = str(folder / "ref.jpg")
        cv2.imwrite(ref_path, frame)
        db.execute("UPDATE cameras SET ref_frame=? WHERE id=?",
                   (ref_path, camera["id"]))
        return analyzer.process_single(
            frame, source=source,
            source_name=f"{camera['code']} · эталонный кадр (t={position_sec:.0f} с)",
            camera_id=camera["id"], demo=demo)

    ref = cv2.imread(ref_path)
    if ref is None:
        raise ValueError(f"Эталонный кадр камеры не найден: {ref_path}")
    return analyzer.process_pair(
        ref, frame, source=source,
        source_name=f"{camera['code']} · t={position_sec:.0f} с",
        camera_id=camera["id"], demo=demo)
