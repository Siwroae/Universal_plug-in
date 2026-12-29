"""Pexels 搜索（可选 API Key）。"""

from __future__ import annotations

from src.providers.base import ProviderError, WallpaperItem, http_get

API = "https://api.pexels.com/v1/search"


def search(query: str, page: int = 1, api_key: str = "", per_page: int = 24) -> tuple[list[WallpaperItem], int]:
    if not api_key:
        return [], 1
    params = {"query": query, "page": max(1, page), "per_page": per_page, "orientation": "landscape"}
    try:
        resp = http_get(API, params=params, headers={"Authorization": api_key})
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise ProviderError(f"Pexels 失败: {exc}") from exc

    items: list[WallpaperItem] = []
    for row in payload.get("photos") or []:
        src = row.get("src") or {}
        item = WallpaperItem(
            id=str(row.get("id") or ""),
            source="pexels",
            title=str(row.get("alt") or "pexels")[:80],
            thumb=src.get("medium") or src.get("small") or "",
            url=src.get("original") or src.get("large2x") or "",
            page_url=row.get("url") or "",
            width=int(row.get("width") or 0),
            height=int(row.get("height") or 0),
            tags=[],
        )
        if item.id and item.url:
            items.append(item)
    total = int(payload.get("total_results") or 0)
    last = max(1, (total + per_page - 1) // per_page) if total else 1
    return items, last
