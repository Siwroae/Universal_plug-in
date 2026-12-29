"""FastAPI application factory."""

from __future__ import annotations

import queue
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles


def _get_vue_dist() -> Path | None:
    if getattr(sys, "frozen", False):
        candidate = Path(sys._MEIPASS) / "ui_vue" / "dist"  # type: ignore[attr-defined]
        if candidate.exists():
            return candidate
    project_root = Path(__file__).resolve().parent.parent.parent
    candidate = project_root / "ui_vue" / "dist"
    return candidate if candidate.exists() else None


@dataclass
class FileJobItem:
    path: str
    name: str
    status: str = "pending"  # pending | running | done | error | skipped
    error: str | None = None
    output: str | None = None


@dataclass
class JobState:
    running: bool = False
    current: int = 0
    total: int = 0
    success: int = 0
    failed_count: int = 0
    current_file: str = ""
    current_name: str = ""
    phase: str = ""
    detail: str = ""
    tile_current: int = 0
    tile_total: int = 0
    percent: float = 0.0
    last_error: str | None = None
    result: dict[str, Any] | None = None
    cancel: bool = False
    logs: list[str] = field(default_factory=list)
    items: dict[str, FileJobItem] = field(default_factory=dict)
    seq: int = 0

    def bump(self) -> None:
        self.seq += 1

    def recompute_percent(self) -> None:
        if self.total <= 0:
            self.percent = 0.0
            return
        finished = self.success + self.failed_count
        if not self.running and finished >= self.total:
            self.percent = 100.0
            return
        unit = 1.0
        if self.phase in ("download", "tile", "face", "realism", "start") and self.current > finished:
            if self.tile_total > 0:
                unit = min(0.98, self.tile_current / self.tile_total)
            elif self.phase == "download":
                unit = 0.03
            elif self.phase in ("face", "realism"):
                unit = 0.95
            else:
                unit = 0.05
        self.percent = min(99.5, (finished + unit) / self.total * 100.0)

    def snapshot(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "current": self.current,
            "total": self.total,
            "success": self.success,
            "failed_count": self.failed_count,
            "current_file": self.current_file,
            "current_name": self.current_name,
            "phase": self.phase,
            "detail": self.detail,
            "tile_current": self.tile_current,
            "tile_total": self.tile_total,
            "percent": self.percent,
            "last_error": self.last_error,
            "result": self.result,
            "logs": self.logs[-80:],
            "seq": self.seq,
            "items": {
                k: {
                    "path": v.path,
                    "name": v.name,
                    "status": v.status,
                    "error": v.error,
                    "output": v.output,
                }
                for k, v in self.items.items()
            },
        }


class AppState:
    def __init__(self) -> None:
        self.log_queue: queue.Queue[str] = queue.Queue()
        self.job = JobState()
        self._job_lock = threading.Lock()
        self._progress_event = threading.Event()

    def log(self, message: str) -> None:
        self.job.logs.append(message)
        if len(self.job.logs) > 500:
            self.job.logs = self.job.logs[-300:]
        self.log_queue.put_nowait(message)
        self.job.bump()
        self._progress_event.set()

    def notify_progress(self) -> None:
        self.job.bump()
        self._progress_event.set()


def create_app(state: AppState) -> FastAPI:
    app = FastAPI(title="Image Studio", version="1.0", docs_url=None, redoc_url=None)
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
