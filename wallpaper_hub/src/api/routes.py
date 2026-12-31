"""HTTP API."""

from __future__ import annotations

import asyncio
import mimetypes
import os
import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from src.core.aggregator import search_wallpapers
from src.core.categories import get_category, public_categories
from src.core.config import _can_write_dir, detect_system_proxy, library_path, load_config, save_config
from src.core.filter import normalize_purity
from src.core.downloader import enqueue as enqueue_download
from src.core.downloader import status as download_status
from src.core import background, favorites, health, image_cache, policy, rotation
from src.core.downloader import retry_failed
from src.core.library import (
    apply_desktop_wallpaper, delete_record, download_and_set, import_folder, load_library,
    refresh_library_sizes, set_favorite,
)
from src.providers.base import (
    async_http_client,
    configured_proxy,
    host_allowed,
    referer_for,
    reset_shared_async_client,
    shared_async_client,
)

router = APIRouter()
_proxy_sem = asyncio.Semaphore(12)
_preview_sem = asyncio.Semaphore(4)


class SearchBody(BaseModel):
    category_id: str = ""
    query: str = ""
    page: int = 1
    sources: list[str] | None = None


class DownloadBody(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)
    category_id: str = ""
    category_name: str = ""


class ConfigBody(BaseModel):
    download_dir: str | None = None
    sources: list[str] | None = None
    purity: str | None = None
    size: str | None = None
    http_proxy: str | None = None
    wallhaven_api_key: str | None = None


@router.get("/categories")
def categories() -> dict[str, Any]:
    return {"categories": public_categories()}


@router.get("/config")
def get_config() -> dict[str, Any]:
    cfg = load_config()
    return {
        "download_dir": cfg["download_dir"],
        "sources": cfg["sources"],
        "purity": cfg["purity"],
        "size": cfg.get("size") or "any",
        "http_proxy": cfg.get("http_proxy") or "",
        "wallhaven_api_key": cfg.get("wallhaven_api_key") or "",
        "run_in_background": bool(cfg.get("run_in_background", True)),
        "suggested_proxy": detect_system_proxy(),
        "source_labels": policy.SOURCES,
    }


@router.post("/config")
def set_config(body: ConfigBody) -> dict[str, Any]:
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    current = load_config()
    purity = normalize_purity(str(updates.get("purity", current.get("purity")) or "sfw"))
    if "wallhaven_api_key" in updates:
        key = str(updates.get("wallhaven_api_key") or "")
    else:
        key = str(current.get("wallhaven_api_key") or "")
    if purity == "nsfw" and not key.strip():
        raise HTTPException(400, "打开 18+ 需要填写 Wallhaven API Key")
    if "download_dir" in updates and not _can_write_dir(Path(str(updates["download_dir"]))):
        # 只改保存目录时要明确告诉用户；和其他设置一起保存时沿用当前可写目录。
        if len(updates) == 1:
            raise HTTPException(
                400,
                "这个文件夹拒绝写入。未签名程序通常不能保存到「图片」「文档」或「桌面」，请改到其他磁盘目录",
            )
        updates.pop("download_dir")
    try:
        save_config(updates)
    except OSError as exc:
        raise HTTPException(400, "设置无法写入本机配置，请检查安全软件是否拦截了 Wallpaper Hub") from exc
    reset_shared_async_client()
    return get_config()


@router.get("/network/check")
def network_check() -> dict[str, Any]:
    return {"results": health.snapshot()}


@router.post("/dialog/folder")
def dialog_folder() -> dict[str, str | None]:
    from src.api.webview import open_folder_dialog

    return {"path": open_folder_dialog()}


@router.post("/search")
def search(body: SearchBody) -> dict[str, Any]:
    cfg = load_config()
    sources = [s for s in cfg["sources"] if body.sources is None or s in body.sources]
    result = search_wallpapers(
        category_id=body.category_id,
        query=body.query,
        page=max(1, body.page),
        sources=sources,
        purity=str(cfg.get("purity") or "sfw"),
        size=str(cfg.get("size") or "any"),
    )
    return result


class SetWallpaperBody(BaseModel):
    item: dict[str, Any] = Field(default_factory=dict)
    category_id: str = ""
    category_name: str = ""


def _online(item: dict) -> dict:
    try:
        return policy.resolve(item)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@lru_cache(maxsize=1)
def _indexed_paths(index: Path, modified: int, size: int) -> frozenset[str]:
    # 按索引版本缓存，避免每个缩略图请求都重新解析整个图库。
    return frozenset(row["path"] for row in load_library() if row.get("path"))


def _in_library(path: str) -> bool:
    index = library_path()
    if not index.exists():
        load_library()
    stat = index.stat()
    return path in _indexed_paths(index, stat.st_mtime_ns, stat.st_size)


def _favorite_match(candidate: dict) -> dict[str, Any] | None:
    ident = str(candidate.get("id") or "")
    source = str(candidate.get("source") or "")
    url = str(candidate.get("url") or "")
    path = str(candidate.get("path") or "")
    for item in favorites.snapshot()["items"]:
        same_id = item.get("id") == ident or (source and item.get("id") == f"{source}:{ident}")
        if not same_id:
            continue
        if url and item.get("url") and item.get("url") != url and not path:
            continue
        return item
    return None


def _set_favorite_file(item: dict[str, Any]) -> dict[str, Any]:
    local = favorites.ensure_local(item)
    path = str(local.get("path") or "")
    if not path:
        raise ValueError("壁纸文件不存在")
    apply_desktop_wallpaper(path)
    return {"ok": True, "path": path, "record": local}


@router.post("/wallpaper/set")
def set_desktop(body: SetWallpaperBody) -> dict[str, Any]:
    stored = _favorite_match(body.item)
    if stored is not None:
        try:
            return _set_favorite_file(stored)
        except Exception as exc:
            raise HTTPException(502, f"设为桌面失败: {exc}") from exc
    if body.item.get("source") == "local":
        path = str(body.item.get("path") or "")
        if not path or not _in_library(path):
            raise HTTPException(400, "请先将文件导入本地图库")
        try:
            apply_desktop_wallpaper(path)
        except Exception as exc:
            raise HTTPException(502, f"设为桌面失败: {exc}") from exc
        return {"ok": True, "path": path, "record": body.item}
    item = _online(body.item)
    cat = get_category(body.category_id) if body.category_id else None
    name = body.category_name or (cat["name"] if cat else "桌面")
    try:
        record = download_and_set(item, name)
    except Exception as exc:
        raise HTTPException(502, f"设为桌面失败: {exc}") from exc
    return {"ok": True, "path": record.get("path") or "", "record": record}


@router.post("/download")
def download(body: DownloadBody) -> dict[str, Any]:
    cat = get_category(body.category_id) if body.category_id else None
    name = body.category_name or (cat["name"] if cat else "未分类")
    return enqueue_download([_online(item) for item in body.items], name)


@router.post("/download/retry")
def retry_downloads() -> dict:
    return retry_failed()


@router.get("/download/status")
def download_job_status() -> dict[str, Any]:
    return download_status()


@router.get("/library")
def library() -> dict[str, Any]:
    items = refresh_library_sizes(load_library())
    groups: dict[str, int] = {}
    for item in items:
        cat = str(item.get("category") or "未分类")
        groups[cat] = groups.get(cat, 0) + 1
    return {"items": items, "groups": groups}


@router.post("/library/delete")
def library_delete(record_id: str, remove_file: bool = False) -> dict[str, bool]:
    delete_record(record_id, remove_file=remove_file)
    return {"ok": True}


class ImportBody(BaseModel):
    path: str = ""


@router.post("/library/import")
def import_library(body: ImportBody) -> dict:
    try:
        return import_folder(body.path or load_config()["download_dir"])
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/library/favorite")
def favorite(record_id: str, favorite: bool) -> dict:
    try:
        item = set_favorite(record_id, favorite)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    if favorite:
        favorites.add(item, "default")
    else:
        favorites.remove(record_id)
    return {"ok": True}


class RotationBody(BaseModel):
    enabled: bool
    minutes: int = Field(ge=1, le=1440)
    start_hour: int = Field(ge=0, le=23)
    end_hour: int = Field(ge=0, le=24)
    favorites_only: bool


@router.get("/rotation")
def rotation_settings() -> dict:
    return rotation.get_settings()


@router.post("/rotation")
def save_rotation(body: RotationBody) -> dict:
    try:
        return rotation.configure(**body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/rotation/{action}")
def change_wallpaper(action: str):
    if action not in ("next", "restore"):
        raise HTTPException(404, "未知操作")
    try:
        return rotation.next_wallpaper() if action == "next" else rotation.restore()
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/library/open")
def open_library_dir() -> dict[str, Any]:
    path = Path(load_config()["download_dir"]).resolve()
    path.mkdir(parents=True, exist_ok=True)
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            import subprocess

            subprocess.Popen(["xdg-open", str(path)])
    except Exception as exc:
        raise HTTPException(502, f"无法打开目录: {exc}") from exc
    return {"ok": True, "path": str(path)}


@router.get("/local")
def local_file(path: str) -> FileResponse:
    target = Path(path).resolve()
    if not _in_library(path):
        raise HTTPException(403, "路径不允许")
    if not target.is_file():
        raise HTTPException(404, "文件不存在")
    mime = mimetypes.guess_type(str(target))[0] or "image/jpeg"
    return FileResponse(target, media_type=mime)


async def _upstream_image(url: str, *, use_proxy: bool) -> tuple[bytes, str]:
    from src.providers.wallhaven import auth_headers

    referer = referer_for(url)
    headers = auth_headers(url, {"Referer": referer, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"})
    if use_proxy:
        client = await shared_async_client()
        close = False
    else:
        client = async_http_client(timeout=45.0, proxy=None, connect=20)
        close = True
    try:
        resp = await client.get(url, headers=headers)
        if resp.status_code >= 400:
            raise HTTPException(502, f"图片代理失败: {resp.status_code}")
        content_type = (resp.headers.get("content-type") or "").split(";")[0]
        if not content_type.startswith("image/"):
            raise HTTPException(502, "图源返回的不是图片")
        data = resp.content
        if not data:
            raise HTTPException(502, "图片代理失败: 空内容")
        return data, content_type
    finally:
        if close:
            await client.aclose()


@router.get("/proxy", response_model=None)
async def proxy_image(url: str = Query(...), preview: bool = False):
    source = policy.image_source(url)
    if not source or not host_allowed(url):
        raise HTTPException(400, "不允许的图片地址")
    hit = image_cache.get(url)
    if hit:
        return FileResponse(
            hit.path,
            media_type=hit.mime,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    start = time.monotonic()
    stage = "preview" if preview else "thumbnail"
    try:
        data, mime = await _fetch_image(url, preview=preview)
    except Exception as exc:
        health.record(source, stage, (time.monotonic() - start) * 1000, "图片请求失败")
        raise
    health.record(source, stage, (time.monotonic() - start) * 1000)
    cached = image_cache.put(url, data, mime)
    if cached:
        return FileResponse(cached.path, media_type=cached.mime, headers={"Cache-Control": "public, max-age=86400"})
    return StreamingResponse(iter([data]), media_type=mime, headers={"Cache-Control": "public, max-age=86400"})


async def _fetch_image(url: str, *, preview: bool = False) -> tuple[bytes, str]:
    # 大图预览与缩略图分开排队，避免原图请求被几十张缩略图挤在后面而长时间显示糊图。
    sem = _preview_sem if preview else _proxy_sem
    async with sem:
        last_exc: Exception | None = None
        data: bytes | None = None
        mime = "image/jpeg"
        attempts = [True]
        if configured_proxy():
            attempts.append(False)
        for use_proxy in attempts:
            try:
                data, mime = await _upstream_image(url, use_proxy=use_proxy)
                last_exc = None
                break
            except HTTPException as exc:
                last_exc = exc
            except Exception as exc:
                last_exc = exc
        if data is None:
            if isinstance(last_exc, HTTPException):
                raise last_exc
            raise HTTPException(502, f"图片代理失败: {last_exc}") from last_exc

    return data, mime


def _favorite_or_404(item_id: str) -> dict[str, Any]:
    for item in favorites.snapshot()["items"]:
        if item.get("id") == item_id:
            return item
    raise HTTPException(404, "收藏记录不存在")


@router.get("/favorites")
def list_favorites() -> dict[str, Any]:
    data = favorites.snapshot()
    for item in data["items"]:
        if item.get("source") == "local" or item.get("downloaded"):
            continue
        try:
            favorites.admit(item)
        except ValueError:
            continue
    return data


class FavoriteBody(BaseModel):
    item: dict[str, Any] = Field(default_factory=dict)
    group_id: str = "default"


@router.post("/favorites")
def add_favorite(body: FavoriteBody) -> dict[str, Any]:
    try:
        return favorites.add(body.item, body.group_id or "default")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/favorites/{item_id}")
def delete_favorite(item_id: str) -> dict[str, bool]:
    favorites.remove(item_id)
    try:
        set_favorite(item_id, False)
    except ValueError:
        pass
    return {"ok": True}


class FavoriteGroupsBody(BaseModel):
    group_ids: list[str] = Field(default_factory=list)


@router.post("/favorites/{item_id}/groups")
def assign_favorite_groups(item_id: str, body: FavoriteGroupsBody) -> dict[str, Any]:
    try:
        return favorites.set_groups(item_id, body.group_ids)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class GroupNameBody(BaseModel):
    name: str


@router.post("/favorites/groups")
def create_favorite_group(body: GroupNameBody) -> dict[str, Any]:
    try:
        return favorites.create_group(body.name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/favorites/groups/{group_id}")
def rename_favorite_group(group_id: str, body: GroupNameBody) -> dict[str, Any]:
    try:
        return favorites.rename_group(group_id, body.name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/favorites/groups/{group_id}")
def delete_favorite_group(group_id: str) -> dict[str, bool]:
    try:
        favorites.delete_group(group_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    rotation.wake()
    return {"ok": True}


@router.post("/favorites/groups/{group_id}/rotation")
def save_favorite_rotation(group_id: str, body: RotationBody) -> dict[str, Any]:
    try:
        group = favorites.configure_rotation(
            group_id, body.enabled, body.minutes, body.start_hour, body.end_hour,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if body.enabled:
        current = rotation.get_settings()
        if current["enabled"]:
            rotation.configure(False, current["minutes"], current["start_hour"], current["end_hour"], current["favorites_only"])
    rotation.wake()
    return group


@router.post("/favorites/{item_id}/download")
def download_favorite(item_id: str) -> dict[str, Any]:
    item = _favorite_or_404(item_id)
    if item.get("downloaded"):
        return {"ok": True, "path": item.get("path") or ""}
    try:
        admitted = favorites.admit(item)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return enqueue_download([admitted], str(item.get("category") or "收藏"))


@router.post("/favorites/{item_id}/desktop")
def set_favorite_desktop(item_id: str) -> dict[str, Any]:
    item = _favorite_or_404(item_id)
    try:
        return _set_favorite_file(item)
    except Exception as exc:
        raise HTTPException(502, f"设为桌面失败: {exc}") from exc


class BackgroundBody(BaseModel):
    enabled: bool


@router.get("/background")
def background_settings() -> dict[str, bool]:
    return {"enabled": background.enabled()}


@router.post("/background")
def save_background(body: BackgroundBody) -> dict[str, bool]:
    return {"enabled": background.set_enabled(body.enabled)}
