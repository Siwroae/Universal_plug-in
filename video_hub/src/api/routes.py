"""HTTP API."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from src.core.aggregator import search_videos
from src.core.categories import public_categories
from src.core.config import (
    ALL_SOURCES,
    BROWSE_SOURCES,
    DEFAULT_MAX_DURATION,
    FOREIGN_SOURCES,
    apply_proxy_env,
    detect_system_proxy,
    load_config,
    normalize_max_duration,
    save_config,
)
from src.core.library import delete_record, load_library, upsert
from src.providers.base import (
    async_http_client,
    configured_proxy,
    host_allowed,
    http_get,
    referer_for,
    reset_shared_async_client,
    shared_async_client,
)
from src.providers.resolve import resolve_share_url

router = APIRouter()
_proxy_sem = asyncio.Semaphore(12)


class SearchBody(BaseModel):
    category_id: str = ""
    query: str = ""
    page: int = 1
    sources: list[str] | None = None


class FavoriteBody(BaseModel):
    item: dict[str, Any] = Field(default_factory=dict)
    category_name: str = ""


class ConfigBody(BaseModel):
    sources: list[str] | None = None
    http_proxy: str | None = None
    proxy_foreign_only: bool | None = None
    youtube_api_key: str | None = None
    instagram_access_token: str | None = None
    pexels_api_key: str | None = None
    pixabay_api_key: str | None = None
    region: str | None = None
    purity: str | None = None
    max_duration: int | None = None


@router.get("/categories")
def categories() -> dict[str, Any]:
    cfg = load_config()
    return {"categories": public_categories(str(cfg.get("purity") or "sfw"))}


@router.get("/config")
def get_config() -> dict[str, Any]:
    cfg = load_config()
    return {
        "sources": cfg["sources"],
        "http_proxy": cfg.get("http_proxy") or "",
        "proxy_foreign_only": bool(cfg.get("proxy_foreign_only", True)),
        "youtube_api_key": cfg.get("youtube_api_key") or "",
        "instagram_access_token": cfg.get("instagram_access_token") or "",
        "pexels_api_key": cfg.get("pexels_api_key") or "",
        "pixabay_api_key": cfg.get("pixabay_api_key") or "",
        "region": cfg.get("region") or "CN",
        "purity": cfg.get("purity") or "sfw",
        "max_duration": normalize_max_duration(cfg.get("max_duration", DEFAULT_MAX_DURATION)),
        "all_sources": list(ALL_SOURCES),
        "browse_sources": list(BROWSE_SOURCES),
        "foreign_sources": sorted(FOREIGN_SOURCES),
        "suggested_proxy": detect_system_proxy(),
        "youtube_mode": "search" if (cfg.get("youtube_api_key") or "") else "channel",
    }


@router.post("/config")
def set_config(body: ConfigBody) -> dict[str, Any]:
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    save_config(updates)
    apply_proxy_env()
    reset_shared_async_client()
    return get_config()


@router.get("/network/check")
def network_check() -> dict[str, Any]:
    probes = {
        "youtube": ("https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=dQw4w9WgXcQ&format=json", "youtube"),
        "bilibili": ("https://api.bilibili.com/x/frontend/finger/spi", "bilibili"),
        "tiktok": ("https://www.tiktok.com/robots.txt", "tiktok"),
        "instagram": ("https://www.instagram.com/robots.txt", "instagram"),
        "dailymotion": ("https://api.dailymotion.com/videos?limit=1", "dailymotion"),
        "peertube": ("https://sepiasearch.org/api/v1/search/videos?search=short&count=1", "peertube"),
        "archive": ("https://archive.org/advancedsearch.php?q=mediatype:movies&rows=1&output=json", "archive"),
        "odysee": ("https://lighthouse.odysee.com/search?s=short&size=1", "odysee"),
        "wikimedia": ("https://commons.wikimedia.org/w/api.php?action=query&format=json&list=search&srsearch=video&srnamespace=6&srlimit=1", "wikimedia"),
        "pexels": ("https://www.pexels.com/robots.txt", "pexels"),
        "pixabay": ("https://pixabay.com/robots.txt", "pixabay"),
        "douyin": ("https://www.douyin.com/robots.txt", "douyin"),
        "kuaishou": ("https://www.kuaishou.com/robots.txt", "kuaishou"),
    }
    results: dict[str, Any] = {}
    for name, (url, source) in probes.items():
        try:
            resp = http_get(url, timeout=8.0, source=source)
            results[name] = {"ok": resp.status_code < 400, "status": resp.status_code}
        except Exception:
            results[name] = {"ok": False, "status": 0}
    return {"proxy": configured_proxy() or "", "results": results}


@router.post("/search")
def search(body: SearchBody) -> dict[str, Any]:
    cfg = load_config()
    sources = body.sources or cfg.get("sources") or list(ALL_SOURCES)
    return search_videos(
        category_id=body.category_id,
        query=body.query,
        page=max(1, body.page),
        sources=sources,
    )


@router.post("/resolve")
def resolve(url: str = Query(...)) -> dict[str, Any]:
    item = resolve_share_url(url)
    if not item:
        raise HTTPException(400, "无法识别该分享链接")
    return {"item": item.to_dict()}


@router.get("/library")
def library() -> dict[str, Any]:
    items = load_library()
    groups: dict[str, int] = {}
    for item in items:
        cat = str(item.get("category") or "未分类")
        groups[cat] = groups.get(cat, 0) + 1
    return {"items": items, "groups": groups}


@router.post("/library")
def library_add(body: FavoriteBody) -> dict[str, Any]:
    if not body.item.get("id") or not body.item.get("source"):
        raise HTTPException(400, "收藏内容不完整")
    return upsert(body.item, body.category_name)


@router.post("/library/delete")
def library_delete(record_id: str) -> dict[str, bool]:
    delete_record(record_id)
    return {"ok": True}


MEDIA_CHUNK_SIZE = 64 * 1024
VIDEO_SUFFIXES = (".mp4", ".webm", ".ogv", ".mov")
_RANGE_HEADERS = ("range", "if-range")
_PASSTHROUGH_HEADERS = (
    "content-type",
    "content-length",
    "content-range",
    "accept-ranges",
    "content-encoding",
    "content-disposition",
    "etag",
    "last-modified",
)
IMAGE_CACHE_CONTROL = "public, max-age=86400"
VIDEO_CACHE_CONTROL = "no-store"


def _is_video_url(url: str) -> bool:
    path = url.split("?", 1)[0].split("#", 1)[0].strip().lower()
    return path.endswith(VIDEO_SUFFIXES)


async def _close_quietly(target: Any) -> None:
    aclose = getattr(target, "aclose", None)
    if aclose is None:
        return
    try:
        await aclose()
    except Exception:
        pass


def _upstream_headers(url: str, request: Request) -> dict[str, str]:
    """媒体请求头：带 Referer 防盗链，并把 Range / If-Range 透传给上游。"""
    video = _is_video_url(url)
    headers = {
        "Referer": referer_for(url),
        "Accept": "video/mp4,video/webm,video/*,*/*;q=0.8" if video else "image/avif,image/webp,image/*,*/*;q=0.8",
        "Accept-Encoding": "identity",
    }
    for name in _RANGE_HEADERS:
        value = request.headers.get(name)
        if value:
            headers[name.title()] = value
    return headers


async def _open_media(
    url: str,
    request: Request,
) -> tuple[httpx.AsyncClient, httpx.Response, bool]:
    """建立上游流式连接：先走应用代理（已配置时），失败回退直连。

    返回 (client, 已读头的流式响应, 是否需要调用方关闭 client)。
    失败时抛 HTTPException(502)，并保证失败连接已关闭。
    """
    headers = _upstream_headers(url, request)
    attempts: list[bool] = [True, False] if configured_proxy() else [False]
    last_exc: Exception | None = None
    for use_proxy in attempts:
        owns_client = not use_proxy
        try:
            client = await shared_async_client() if use_proxy else async_http_client(timeout=45.0, proxy=None)
        except Exception as exc:
            last_exc = exc
            continue
        try:
            resp = await client.send(client.build_request("GET", url, headers=headers), stream=True)
        except Exception as exc:
            last_exc = exc
            if owns_client:
                await _close_quietly(client)
            continue
        if not 200 <= resp.status_code < 300:
            last_exc = HTTPException(502, f"媒体代理失败: {resp.status_code}")
            await _close_quietly(resp)
            if owns_client:
                await _close_quietly(client)
            continue
        length = (resp.headers.get("content-length") or "").strip()
        if length == "0":
            last_exc = HTTPException(502, "媒体代理失败: 空内容")
            await _close_quietly(resp)
            if owns_client:
                await _close_quietly(client)
            continue
        return client, resp, owns_client
    if isinstance(last_exc, HTTPException):
        raise last_exc
    raise HTTPException(502, f"媒体代理失败: {last_exc}") from last_exc


async def _iter_media(
    client: httpx.AsyncClient,
    resp: httpx.Response,
    owns_client: bool,
) -> AsyncIterator[bytes]:
    """按 64KB 分块转发上游媒体体，结束后一定关闭响应（与自建 client）。"""
    try:
        async for chunk in resp.aiter_raw(MEDIA_CHUNK_SIZE):
            if chunk:
                yield chunk
    finally:
        # 关闭响应即把连接还给连接池；共享 client 常驻，不在这里关闭。
        await _close_quietly(resp)
        if owns_client:
            await _close_quietly(client)


def _outgoing_headers(resp: httpx.Response, content_type: str, *, video: bool) -> dict[str, str]:
    headers: dict[str, str] = {}
    for name in _PASSTHROUGH_HEADERS:
        value = resp.headers.get(name)
        if value:
            headers[name] = value
    headers["content-type"] = content_type
    if resp.status_code == 206:
        headers.setdefault("accept-ranges", "bytes")
    headers["cache-control"] = VIDEO_CACHE_CONTROL if video else IMAGE_CACHE_CONTROL
    return headers


@router.get("/proxy", response_model=None)
async def proxy_image(request: Request, url: str = Query(...)) -> StreamingResponse:
    if not host_allowed(url):
        raise HTTPException(400, "不允许的媒体地址")
    video = _is_video_url(url)
    async with _proxy_sem:
        client, resp, owns_client = await _open_media(url, request)
    try:
        content_type = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
        if video or content_type.startswith("video/"):
            video = True
            if not content_type.startswith("video/"):
                content_type = "video/webm" if url.split("?", 1)[0].lower().endswith(".webm") else "video/mp4"
        elif not content_type.startswith("image/"):
            content_type = "image/jpeg"
        headers = _outgoing_headers(resp, content_type, video=video)
        return StreamingResponse(
            _iter_media(client, resp, owns_client),
            status_code=resp.status_code,
            media_type=content_type,
            headers=headers,
        )
    except BaseException:
        await _close_quietly(resp)
        if owns_client:
            await _close_quietly(client)
        raise
