"""Unsplash 搜索（可选 API Key）。"""

from __future__ import annotations

from src.providers.base import ProviderError, WallpaperItem, http_get

API = "https://api.unsplash.com/search/photos"


def search(query: str, page: int = 1, api_key: str = "", per_page: int = 24) -> tuple[list[WallpaperItem], int]:
    if not api_key:
        return [], 1
    params = {"query": query, "page": max(1, page), "per_page": per_page, "orientation": "landscape"}
    try:
        resp = http_get(API, params=params, headers={"Authorization": f"Client-ID {api_key}"})
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise ProviderError(f"Unsplash 失败: {exc}") from exc

    items: list[WallpaperItem] = []
    for row in payload.get("results") or []:
        urls = row.get("urls") or {}
        item = WallpaperItem(
            id=str(row.get("id") or ""),
            source="unsplash",
            title=str(row.get("alt_description") or row.get("description") or "unsplash")[:80],
            thumb=urls.get("small") or urls.get("thumb") or "",
            url=urls.get("full") or urls.get("regular") or "",
            page_url=(row.get("links") or {}).get("html") or "",
            width=int(row.get("width") or 0),
            height=int(row.get("height") or 0),
            tags=[t.get("title") for t in (row.get("tags") or []) if isinstance(t, dict) and t.get("title")],
        )
        if item.id and item.url:
            items.append(item)
    total_pages = int(payload.get("total_pages") or 1)
    return items, max(1, total_pages)
