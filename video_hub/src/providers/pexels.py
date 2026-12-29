"""Pexels Videos 官方 API（需 Key）。"""

from __future__ import annotations

from typing import Any

from src.providers.base import ProviderError, VideoItem, http_error, http_get

API = "https://api.pexels.com/v1/videos/search"


def _pick_file(files: list[dict[str, Any]]) -> str:
    mp4s = [f for f in files if str(f.get("file_type") or "").endswith("mp4") or str(f.get("link") or "").endswith(".mp4")]
    candidates = mp4s or files
    def score(row: dict[str, Any]) -> tuple[int, int]:
        w = int(row.get("width") or 0)
        h = int(row.get("height") or 0)
        portrait = 1 if h >= w else 0
        closeness = -abs(w - 720)
        return portrait, closeness
    ranked = sorted(candidates, key=score, reverse=True)
    return str((ranked[0].get("link") if ranked else "") or "")


def search(query: str, page: int, per_page: int, api_key: str) -> tuple[list[VideoItem], bool]:
    if not api_key:
        return [], False
    try:
        resp = http_get(
            API,
            params={
                "query": (query or "nature").strip(),
                "orientation": "portrait",
                "page": max(1, page),
                "per_page": min(per_page, 24),
            },
            headers={"Authorization": api_key},
            source="pexels",
            timeout=16.0,
        )
        if resp.status_code == 401:
            raise ProviderError("Pexels API Key 无效")
        resp.raise_for_status()
        payload = resp.json()
    except ProviderError:
        raise
    except Exception as exc:
        raise http_error("Pexels", exc) from exc

    items: list[VideoItem] = []
    for row in payload.get("videos") or []:
        vid = str(row.get("id") or "")
        media = _pick_file(list(row.get("video_files") or []))
        if not vid or not media:
            continue
        user = row.get("user") or {}
        items.append(
            VideoItem(
                id=vid,
                source="pexels",
                title=str(row.get("url") or f"Pexels {vid}").rstrip("/").split("/")[-1].replace("-", " ") or f"Pexels {vid}",
                author=str(user.get("name") or "Pexels"),
                thumb=str(row.get("image") or ""),
                page_url=str(row.get("url") or f"https://www.pexels.com/video/{vid}/"),
                media_url=media,
                duration=int(row.get("duration") or 0),
                region="foreign",
                hint="Video by Pexels",
            )
        )
    total = int(payload.get("total_results") or 0)
    has_more = bool(payload.get("next_page")) or (bool(total) and total > page * min(per_page, 24))
    return items, has_more
