"""Zerochan 动漫壁纸，免 Key。"""

from __future__ import annotations

from urllib.parse import quote

from src.providers.base import APP_UA, WallpaperItem, host_allowed, http_error, http_get

API = "https://www.zerochan.net"


def search(query: str, page: int = 1, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    q = (query or "").strip().replace("_", " ")
    path = f"/{quote(q)}" if q else "/"
    try:
        resp = http_get(
            API + path,
            params={"json": "1", "l": str(limit), "p": str(max(1, page))},
            headers={
                "User-Agent": APP_UA,
                "Accept": "application/json,text/plain,*/*",
                "Referer": "https://www.zerochan.net/",
            },
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise http_error("Zerochan", exc) from exc

    rows = payload.get("items") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        rows = []
    items: list[WallpaperItem] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        url = str(row.get("full") or row.get("large") or row.get("medium") or row.get("thumbnail") or "")
        thumb = str(row.get("thumbnail") or row.get("medium") or url)
        if not url or not host_allowed(url):
            continue
        title = str(row.get("name") or row.get("tag") or row.get("id") or "Zerochan")
        items.append(
            WallpaperItem(
                id=str(row.get("id") or title),
                source="zerochan",
                title=title[:80],
                thumb=thumb,
                url=url,
                page_url=f"https://www.zerochan.net/{row.get('id') or ''}",
                width=int(row.get("width") or 0),
                height=int(row.get("height") or 0),
                tags=[q] if q else ["zerochan"],
            )
        )
    last = page + (1 if len(items) >= limit else 0)
    return items, max(1, last)
