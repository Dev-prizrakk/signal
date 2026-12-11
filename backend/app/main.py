"""FastAPI-приложение «Сигнал»: сборка, роутеры, статика."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import db, seed
from .routers import analyze, cameras, current_state, incidents, lights, overview, settings
from .services import jobs
from .settings import ROOT, STORAGE

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("signal")

FRONTEND_DIST = ROOT / "backend" / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    seed.seed()
    # Задания не переживают перезапуск: помечаем зависшие проверки.
    stale = db.query("SELECT id FROM analyses WHERE status IN ('pending','processing')")
    if stale:
        db.execute("UPDATE analyses SET status='error', error=?, finished_at=? "
                   "WHERE status IN ('pending','processing')",
                   ("Прервано перезапуском сервера", db.now()))
        logger.warning("Отмечено прерванных проверок: %d", len(stale))
    logger.info("«Сигнал» запущен. Хранилище: %s", STORAGE)
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Сигнал", version="1.0.0", lifespan=lifespan)
    app.mount("/storage", StaticFiles(directory=STORAGE), name="storage")

    for router in (overview.api, incidents.api, cameras.api,
                   analyze.api, current_state.api, lights.api, settings.api):
        app.include_router(router)

    @app.get("/api/jobs/{job_id}")
    def job_state(job_id: str):
        state = jobs.job_status(job_id)
        if state is None:
            from fastapi import HTTPException
            raise HTTPException(404, "Задание не найдено")
        return state

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    if FRONTEND_DIST.is_dir() and (FRONTEND_DIST / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"),
                  name="assets")

        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(FRONTEND_DIST / "index.html")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            candidate = FRONTEND_DIST / path
            if candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST / "index.html")
    else:  # пока frontend не собран — понятная заглушка
        @app.get("/", include_in_schema=False)
        def stub():
            return {"app": "Сигнал", "hint":
                    "Frontend не собран: выполните сборку в frontend/ (см. README_PROJECT.md)"}

    return app


app = create_app()
