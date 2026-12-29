"""维基共享资源，免 Key。"""

from __future__ import annotations

from src.providers.base import WIKI_UA, WallpaperItem, http_error, http_get

API = "https://commons.wikimedia.org/w/api.php"


def search(query: str, page: int = 1, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    q = (query or "landscape wallpaper").strip()
    offset = (max(1, page) - 1) * limit
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": f"filetype:bitmap {q}",
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "gsroffset": str(offset),
        "prop": "imageinfo",
        "iiprop": "url|size|mime",
        "iiurlwidth": "640",
    }
    try:
        resp = http_get(
            API,
            params=params,
            headers={
                "User-Agent": WIKI_UA,
                "Accept": "application/json",
                "Api-User-Agent": WIKI_UA,
            },
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise http_error("Wikimedia", exc) from exc

    pages = (payload.get("query") or {}).get("pages") or {}
    items: list[WallpaperItem] = []
    for row in pages.values() if isinstance(pages, dict) else []:
        info = (row.get("imageinfo") or [{}])[0]
        mime = str(info.get("mime") or "")
        url = str(info.get("url") or "")
        if not url or not mime.startswith("image/"):
            continue
        if mime not in {"image/jpeg", "image/png", "image/webp"}:
            continue
        thumb = str(info.get("thumburl") or url)
        title = str(row.get("title") or "Wikimedia").replace("File:", "")
        items.append(
            WallpaperItem(
                id=str(row.get("pageid") or title),
                source="wikimedia",
                title=title[:80],
                thumb=thumb,
                url=url,
                page_url=f"https://commons.wikimedia.org/wiki/{row.get('title') or ''}",
                width=int(info.get("width") or 0),
                height=int(info.get("height") or 0),
                tags=[q],
            )
        )
    last = page + (1 if len(items) >= limit else 0)
    return items, max(1, last)
