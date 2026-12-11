"""Первичее наполнение базы: тестовые пользователи и камеры.

Все демонстрационные данные маркируются: пользователи — тестовые,
камеры с записями из task-source — демонстрационные источники.
Адреса и координаты берутся только из предоставленных материалов.
"""
import logging

from . import db
from .settings import CAMERA_ROWS, DEMO_VIDEOS

logger = logging.getLogger(__name__)

TEST_USERS = [
    ("admin", "Тестовый администратор", "admin"),
    ("operator", "Тестовый оператор", "operator"),
]


def seed() -> None:
    for login, name, role in TEST_USERS:
        if not db.query_one("SELECT id FROM users WHERE login=?", (login,)):
            db.execute(
                "INSERT INTO users(login, display_name, role, created_at) "
                "VALUES(?,?,?,?)", (login, name, role, db.now()))

    for code, title, lat, lon in CAMERA_ROWS:
        row = db.query_one("SELECT id FROM cameras WHERE code=?", (code,))
        if row:
            continue
        demo = code in DEMO_VIDEOS and DEMO_VIDEOS[code].is_file()
        if demo:
            note = ("Демонстрационный источник: видеозапись из task-source/Хакатон, "
                    "не подключение к городской камере.")
        elif code == "CAM-02":
            note = ("Видеозапись не предоставлена; предоставленный файл «Видео 2» "
                    "полностью совпадает с записью CAM-01 и повторно не подключался.")
        else:
            note = ("Видеозапись не предоставлена в исходных материалах. "
                    "Координаты — из таблицы «Данные по видео 1-10».")
        db.execute(
            "INSERT INTO cameras(code, title, address, lat, lon, source, status, "
            "video_path, note) VALUES(?,?,?,?,?,?,?,?,?)",
            (code, title or f"Участок {code}", title, lat, lon,
             "demo-video" if demo else "none",
             "online" if demo else "not_connected",
             str(DEMO_VIDEOS[code]) if demo else None, note))
    logger.info("Демо-данные инициализированы")
