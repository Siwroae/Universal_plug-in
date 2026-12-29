"""FastAPI application factory."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles


class NoCacheStaticFiles(StaticFiles):
    """HTML 不发缓存，避免 WebView2/浏览器缓存旧入口导致新包仍加载旧前端。"""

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
    app = FastAPI(title="Video Hub", version="1.0", docs_url=None, redoc_url=None)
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
        app.mount("/", NoCacheStaticFiles(directory=str(vue_dist), html=True), name="static")
    return app
