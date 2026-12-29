"""必应每日壁纸。"""

from __future__ import annotations

from src.providers.base import ProviderError, WallpaperItem, http_get

API = "https://www.bing.com/HPImageArchive.aspx"


def search(page: int = 1) -> tuple[list[WallpaperItem], int]:
    idx = max(0, (max(1, page) - 1) * 8)
    if idx > 14:
        return [], 2
    params = {"format": "js", "idx": idx, "n": 8, "mkt": "zh-CN"}
    try:
        resp = http_get(API, params=params)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise ProviderError(f"必应壁纸失败: {exc}") from exc

    items: list[WallpaperItem] = []
    for row in payload.get("images") or []:
        rel = str(row.get("url") or "")
        if not rel:
            continue
        url = "https://www.bing.com" + rel
        title = str(row.get("copyright") or row.get("title") or "Bing")
        items.append(
            WallpaperItem(
                id=str(row.get("startdate") or title),
                source="bing",
                title=title[:80],
                thumb=url,
                url=url,
                page_url="https://www.bing.com",
                width=1920,
                height=1080,
                tags=["每日精选"],
            )
        )
    return items, 2
