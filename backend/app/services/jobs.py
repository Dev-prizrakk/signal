"""Фоновые задания: реестр и одиночный исполнитель.

Все тяжёлые CV-расчёты уходят в один поток-исполнитель, чтобы
не блокировать API и не устраивать гонку за ядра CPU.
"""
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Lock
from uuid import uuid4

logger = logging.getLogger(__name__)

JOBS: dict[str, dict] = {}
JOBS_LOCK = Lock()
EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="signal-job")


def submit(title: str, fn, *args, **kwargs) -> dict:
    job_id = uuid4().hex
    job = {
        "id": job_id,
        "title": title,
        "state": "queued",
        "total": 0,
        "completed": 0,
        "analysis_id": None,
        "error": None,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    with JOBS_LOCK:
        JOBS[job_id] = job

    def run():
        job["state"] = "running"
        try:
            result = fn(*args, **kwargs)
            if isinstance(result, dict):
                job.update(result)
        except Exception as exc:  # noqa: BLE001 — ошибка уходит в статус задания
            logger.exception("Задание «%s» упало", title)
            job["state"] = "error"
            job["error"] = str(exc) or exc.__class__.__name__
        else:
            job["state"] = "done"

    EXECUTOR.submit(run)
    return job


def job_status(job_id: str) -> dict | None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        return dict(job) if job else None
