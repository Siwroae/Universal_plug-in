"""FastAPI application factory."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles


class NoCacheStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):  # type: ignore[override]
        response = await super().get_response(path, scope)
        if "text/html" in (response.headers.get("content-type") or ""):
            response.headers["Cache-Control"] = "no-cache"
        return response


def _get_vue_dist() -> Path | None:
    if getattr(sys, "frozen", False):
        candidate = Path(sys._MEIPASS) / "ui_vue" / "dist"  # type: ignore[attr-defined]
        if candidate.exists():
            return candidate
    project_root = Path(__file__).resolve().parent.parent.parent
    candidate = project_root / "ui_vue" / "dist"
    return candidate if candidate.exists() else None


def create_app() -> FastAPI:
    app = FastAPI(title="Wallpaper Hub", version="1.1.0", docs_url=None, redoc_url=None)
    from src.api.routes import router

    app.include_router(router, prefix="/api")

    vue_dist = _get_vue_dist()
    if vue_dist:
        app.mount("/", NoCacheStaticFiles(directory=str(vue_dist), html=True), name="static")
    return app
