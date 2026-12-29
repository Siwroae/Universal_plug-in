"""Pixabay 图片搜索（需 API Key）。"""

from __future__ import annotations

from src.providers.base import ProviderError, WallpaperItem, http_get

API = "https://pixabay.com/api/"


def search(query: str, page: int = 1, api_key: str = "", per_page: int = 24) -> tuple[list[WallpaperItem], int]:
    if not api_key:
        return [], 1
    params = {
        "key": api_key,
        "q": (query or "wallpaper").strip(),
        "image_type": "photo",
        "orientation": "horizontal",
        "safesearch": "true",
        "page": max(1, page),
        "per_page": min(max(per_page, 3), 20),
    }
    try:
        resp = http_get(API, params=params)
        if resp.status_code == 400:
            raise ProviderError("Pixabay API Key 无效或参数错误")
        resp.raise_for_status()
        payload = resp.json()
    except ProviderError:
        raise
    except Exception as exc:
        raise ProviderError(f"Pixabay 失败: {exc}") from exc

    items: list[WallpaperItem] = []
    for row in payload.get("hits") or []:
        vid = str(row.get("id") or "")
        url = str(row.get("largeImageURL") or row.get("webformatURL") or "")
        if not vid or not url:
            continue
        items.append(
            WallpaperItem(
                id=vid,
                source="pixabay",
                title=str(row.get("tags") or f"Pixabay {vid}")[:80],
                thumb=str(row.get("webformatURL") or url),
                url=url,
                page_url=str(row.get("pageURL") or f"https://pixabay.com/photos/{vid}/"),
                width=int(row.get("imageWidth") or 0),
                height=int(row.get("imageHeight") or 0),
                tags=[part.strip() for part in str(row.get("tags") or "").split(",") if part.strip()],
            )
        )
    total = int(payload.get("totalHits") or 0)
    page_size = min(max(per_page, 3), 20)
    last = max(1, (total + page_size - 1) // page_size) if total else 1
    return items, last
