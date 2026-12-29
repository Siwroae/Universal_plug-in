"""Flickr 公共图片流，免 Key。"""

from __future__ import annotations

import json
import re

from src.providers.base import ProviderError, WallpaperItem, http_get

API = "https://www.flickr.com/services/feeds/photos_public.gne"


def _larger(url: str) -> str:
    return re.sub(r"_[smt]\.(jpg|jpeg|png|webp)$", r"_b.\1", url, flags=re.I)


def search(query: str, page: int = 1, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    q = (query or "wallpaper").strip().replace(" ", ",")
    params = {
        "format": "json",
        "nojsoncallback": "1",
        "tags": q,
        "tagmode": "all",
    }
    try:
        resp = http_get(API, params=params)
        resp.raise_for_status()
        text = resp.text.strip()
        if text.startswith("jsonFlickrFeed("):
            text = text[len("jsonFlickrFeed(") :].rstrip(");")
        payload = json.loads(text)
    except Exception as exc:
        raise ProviderError(f"Flickr 失败: {exc}") from exc

    rows = payload.get("items") or []
    start = (max(1, page) - 1) * limit
    slice_rows = rows[start : start + limit]
    items: list[WallpaperItem] = []
    for row in slice_rows:
        media = row.get("media") or {}
        thumb = str(media.get("m") or "")
        url = _larger(thumb) if thumb else ""
        if not url:
            continue
        title = str(row.get("title") or "Flickr")[:80] or "Flickr"
        items.append(
            WallpaperItem(
                id=str(row.get("link") or title),
                source="flickr",
                title=title,
                thumb=thumb or url,
                url=url,
                page_url=str(row.get("link") or url),
                width=1920,
                height=1080,
                tags=[t.strip() for t in str(row.get("tags") or "").split() if t.strip()][:8] or [q],
            )
        )
    last = page + (1 if len(rows) > start + limit else 0)
    return items, max(1, last)
