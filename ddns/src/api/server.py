"""FastAPI application factory."""

import queue
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.core.config import LogCallback, load_config, save_config
from src.core.models import AppConfig, TaskDict
from src.core.service import DDNSService
from src.providers import PROVIDER_LIST


def _get_vue_dist() -> Path | None:
    if getattr(sys, "frozen", False):
        candidate = Path(sys._MEIPASS) / "ui_vue" / "dist"  # type: ignore[attr-defined]
        if candidate.exists():
            return candidate
    project_root = Path(__file__).resolve().parent.parent.parent
    candidate = project_root / "ui_vue" / "dist"
    return candidate if candidate.exists() else None


class AppState:
    def __init__(self) -> None:
        self.config: AppConfig = load_config()
        self.log_queue: queue.Queue[str] = queue.Queue()
        self.public_ip: str | None = None
        self.ip_error: str | None = None
        self.service: DDNSService | None = None
        self._sessions: set[str] = set()

    def log(self, message: str) -> None:
        self.log_queue.put_nowait(message)

    @property
    def service_running(self) -> bool:
        return self.service.running if self.service else False


def create_app(state: AppState) -> FastAPI:
    app = FastAPI(title="动态 DDNS", version="2.0", docs_url=None, redoc_url=None)
    app.state.state = state

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from src.api.routes import router
    app.include_router(router, prefix="/api")

    vue_dist = _get_vue_dist()
    if vue_dist:
        app.mount("/", StaticFiles(directory=str(vue_dist), html=True), name="static")

    return app
