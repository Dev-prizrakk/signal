"""Общие настройки приложения «Сигнал».

Пути и пределы загрузки читаются из backend/config.yaml (секция app),
параметры компьютерного зрения — из секции pairs (использует app.cv).
"""
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]          # glm-signal/
BACKEND_DIR = ROOT / "backend"
STORAGE = ROOT / "storage"
CONFIG_PATH = BACKEND_DIR / "config.yaml"
WEIGHTS_DIR = BACKEND_DIR / "weights"

DB_PATH = STORAGE / "signal.db"
UPLOAD_IMAGES = STORAGE / "uploads" / "images"
UPLOAD_VIDEOS = STORAGE / "uploads" / "videos"
PAIRS_DIR = STORAGE / "pairs"
FRAMES_DIR = STORAGE / "frames"
INBOX_DIR = STORAGE / "inbox"

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}

MAX_IMAGE_BYTES = 25 * 1024 * 1024
MAX_VIDEO_BYTES = 2 * 1024 * 1024 * 1024

# Демонстрационные записи, найденные в task-source/Хакатон.
# Путь не хардкодится: первый .mp4 в соответствующей папке.
DEMO_VIDEO_FOLDERS = {
    "CAM-01": ROOT / "task-source/Хакатон/Видео 1",
    "CAM-10": ROOT / "task-source/Хакатон/Видео 10",
}


def _resolve_demo_videos() -> dict[str, Path]:
    videos = {}
    for code, folder in DEMO_VIDEO_FOLDERS.items():
        if folder.is_dir():
            mp4s = sorted(folder.glob("*.mp4"))
            if mp4s:
                videos[code] = mp4s[0]
    return videos


DEMO_VIDEOS = _resolve_demo_videos()

# Координаты участков из «Данные по видео 1-10 в табличном виде.xlsx».
CAMERA_ROWS = [
    ("CAM-01", "Неглинная ул., д.23/25, 16/14с1 — Рахмановский пер., д.1", 55.765009, 37.619860),
    ("CAM-02", None, 55.765009, 37.619860),
    ("CAM-03", None, 55.722631, 37.656215),
    ("CAM-04", None, 55.733858, 37.662329),
    ("CAM-05", None, 55.746377, 37.626265),
    ("CAM-06", None, 55.735153, 37.594848),
    ("CAM-07", None, 55.743253, 37.677025),
    ("CAM-08", None, 55.724207, 37.626503),
    ("CAM-09", None, 55.869014, 37.638819),
    ("CAM-10", "Дежнева пр-д — Юрловский пр-д, д.13 — Северный б-р, д.2", 55.869275, 37.621139),
]


@lru_cache(maxsize=1)
def app_config() -> dict:
    with CONFIG_PATH.open(encoding="utf-8-sig") as file:
        return yaml.safe_load(file) or {}


def app_section() -> dict:
    return app_config().get("app") or {}
