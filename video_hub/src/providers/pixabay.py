"""Pixabay Videos 官方 API（需 Key）。"""

from __future__ import annotations

from typing import Any

from src.providers.base import ProviderError, VideoItem, http_error, http_get

API = "https://pixabay.com/api/videos/"


def _pick_clip(videos: dict[str, Any]) -> tuple[str, str]:
    for key in ("medium", "small", "tiny", "large"):
        row = videos.get(key) or {}
        url = str(row.get("url") or "")
        if url:
            thumb = str(row.get("thumbnail") or "")
            return url, thumb
    return "", ""


def search(query: str, page: int, per_page: int, api_key: str) -> tuple[list[VideoItem], bool]:
    if not api_key:
        return [], False
    try:
        resp = http_get(
            API,
            params={
                "key": api_key,
                "q": (query or "nature").strip(),
                "page": max(1, page),
                "per_page": min(max(per_page, 3), 20),
                "video_type": "all",
            },
            source="pixabay",
            timeout=16.0,
        )
        if resp.status_code == 400:
            raise ProviderError("Pixabay API Key 无效或参数错误")
        resp.raise_for_status()
        payload = resp.json()
    except ProviderError:
        raise
    except Exception as exc:
        raise http_error("Pixabay", exc) from exc

    items: list[VideoItem] = []
    for row in payload.get("hits") or []:
        vid = str(row.get("id") or "")
        media, thumb = _pick_clip(row.get("videos") or {})
        if not vid or not media:
            continue
        items.append(
            VideoItem(
                id=vid,
                source="pixabay",
                title=str(row.get("tags") or f"Pixabay {vid}"),
                author=str(row.get("user") or "Pixabay"),
                thumb=thumb or str(row.get("userImageURL") or ""),
                page_url=str(row.get("pageURL") or f"https://pixabay.com/videos/id-{vid}/"),
                media_url=media,
                duration=int(row.get("duration") or 0),
                region="foreign",
                hint="Video by Pixabay",
            )
        )
    total = int(payload.get("totalHits") or payload.get("total") or 0)
    page_size = min(max(per_page, 3), 20)
    has_more = bool(total) and page * page_size < total
    return items, has_more
