"""SQLite-хранилище «Сигнала»: схема и помощники.

Соединения короткоживущие (по одному на вызов), WAL-режим позволяет
безопасно читать и писать из разных потоков (воркеры заданий и запросы API).
"""
import json
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from .settings import DB_PATH, STORAGE

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    login TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'operator',
    is_test INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cameras (
    id INTEGER PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    address TEXT,
    lat REAL,
    lon REAL,
    source TEXT NOT NULL DEFAULT 'none',
    status TEXT NOT NULL DEFAULT 'not_connected',
    video_path TEXT,
    ref_frame TEXT,
    note TEXT
);

CREATE TABLE IF NOT EXISTS traffic_lights (
    id INTEGER PRIMARY KEY,
    camera_id INTEGER REFERENCES cameras(id),
    kind TEXT NOT NULL,
    mount TEXT NOT NULL DEFAULT 'unknown',
    ref_box TEXT,
    status TEXT NOT NULL DEFAULT 'ok',
    confirmed_normal INTEGER NOT NULL DEFAULT 0,
    first_seen_at TEXT NOT NULL,
    last_analyzed_at TEXT,
    last_analysis_id INTEGER,
    note TEXT
);

CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    finished_at TEXT,
    source TEXT NOT NULL,
    source_name TEXT,
    camera_id INTEGER REFERENCES cameras(id),
    status TEXT NOT NULL DEFAULT 'pending',
    mode TEXT NOT NULL DEFAULT 'detect',
    error TEXT,
    ref_path TEXT,
    cur_path TEXT,
    aligned_path TEXT,
    annotated_path TEXT,
    annotated_ref_path TEXT,
    alignment TEXT,
    lights_found INTEGER NOT NULL DEFAULT 0,
    alerts INTEGER NOT NULL DEFAULT 0,
    warnings INTEGER NOT NULL DEFAULT 0,
    timings TEXT,
    demo INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS analysis_lights (
    id INTEGER PRIMARY KEY,
    analysis_id INTEGER NOT NULL REFERENCES analyses(id),
    light_id INTEGER REFERENCES traffic_lights(id),
    number INTEGER NOT NULL,
    kind TEXT,
    mount TEXT,
    ref_box TEXT,
    cur_box TEXT,
    status TEXT NOT NULL,
    defect TEXT,
    reason TEXT,
    confidence REAL,
    ref_confidence REAL,
    cur_confidence REAL,
    metrics TEXT,
    crop_path TEXT,
    ref_crop_path TEXT
);

CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    analysis_id INTEGER REFERENCES analyses(id),
    camera_id INTEGER REFERENCES cameras(id),
    light_id INTEGER REFERENCES traffic_lights(id),
    type TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    reporter TEXT NOT NULL DEFAULT 'Система',
    assignee_id INTEGER REFERENCES users(id),
    ref_image TEXT,
    cur_image TEXT,
    crop_image TEXT,
    ref_crop_image TEXT,
    demo INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS incident_events (
    id INTEGER PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id),
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    kind TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    text TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS catalog_files (
    path TEXT PRIMARY KEY,
    mtime REAL NOT NULL,
    analysis_id INTEGER REFERENCES analyses(id)
);

CREATE INDEX IF NOT EXISTS idx_analysis_lights_analysis ON analysis_lights(analysis_id);
CREATE INDEX IF NOT EXISTS idx_incidents_camera ON incidents(camera_id);
CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents(status);
CREATE INDEX IF NOT EXISTS idx_analysis_lights_light ON analysis_lights(light_id);
"""

DEFAULT_SETTINGS = {
    "model_conf": 0.25,
    "video_sample_sec": 30,
    "video_max_frames": 10,
    "tilt_warn_deg": 10.0,
    "tilt_alert_deg": 13.0,
}

# Простые миграции для существующей базы.
MIGRATIONS = [
    "ALTER TABLE analyses ADD COLUMN annotated_path TEXT",
    "ALTER TABLE analyses ADD COLUMN alignment TEXT",
    "ALTER TABLE analyses ADD COLUMN annotated_ref_path TEXT",
    "ALTER TABLE analysis_lights ADD COLUMN ref_confidence REAL",
    "ALTER TABLE analysis_lights ADD COLUMN cur_confidence REAL",
    "ALTER TABLE incidents ADD COLUMN ref_crop_image TEXT",
]


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def day_bounds(day: date) -> tuple[str, str]:
    # created_at timestamps are stored as naive local ISO strings.
    return day.isoformat(), (day + timedelta(days=1)).isoformat()


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def query(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    with connect() as conn:
        return conn.execute(sql, params).fetchall()


def query_one(sql: str, params: tuple = ()) -> sqlite3.Row | None:
    with connect() as conn:
        return conn.execute(sql, params).fetchone()


def execute(sql: str, params: tuple = ()) -> int:
    """Выполнить запись и вернуть lastrowid."""
    with connect() as conn:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.lastrowid


def executemany(sql: str, rows: list[tuple]) -> None:
    with connect() as conn:
        conn.executemany(sql, rows)
        conn.commit()


def get_setting(key: str, default=None):
    row = query_one("SELECT value FROM settings WHERE key=?", (key,))
    return json.loads(row["value"]) if row else default


def set_setting(key: str, value) -> None:
    execute(
        "INSERT INTO settings(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)),
    )


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        for sql in MIGRATIONS:
            try:
                conn.execute(sql)
            except sqlite3.OperationalError as exc:
                if "duplicate column" not in str(exc):
                    raise
        conn.commit()
    for key, value in DEFAULT_SETTINGS.items():
        if get_setting(key) is None:
            set_setting(key, value)


def storage_url(path: str | None) -> str | None:
    """Путь внутри storage/ -> URL, который отдаёт бэкенд."""
    if not path:
        return None
    relative = Path(path).resolve().relative_to(STORAGE).as_posix()
    return f"/storage/{relative}"
