"""NASA Images 公开接口，免 Key。"""

from __future__ import annotations

from src.providers.base import WallpaperItem, http_error, http_get

API = "https://images-api.nasa.gov/search"


def search(query: str, page: int = 1, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    q = (query or "earth").strip()
    try:
        resp = http_get(
            API,
            params={
                "q": q,
                "media_type": "image",
                "page": str(max(1, page)),
                "page_size": str(min(limit, 100)),
            },
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise http_error("NASA", exc) from exc

    collection = payload.get("collection") or {}
    rows = collection.get("items") or []
    meta = collection.get("metadata") or {}
    total = int(meta.get("total_hits") or 0)
    items: list[WallpaperItem] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        data = (row.get("data") or [{}])[0]
        links = row.get("links") or []
        thumb = ""
        full = ""
        for link in links:
            if not isinstance(link, dict):
                continue
            href = str(link.get("href") or "")
            if not href:
                continue
            if link.get("rel") == "preview" or link.get("render") == "image":
                thumb = thumb or href
                full = href
            if "orig" in href or "~large" in href:
                full = href
        if not full:
            continue
        nasa_id = str(data.get("nasa_id") or data.get("nasaid") or full)
        title = str(data.get("title") or nasa_id)
        items.append(
            WallpaperItem(
                id=nasa_id,
                source="nasa",
                title=title[:80],
                thumb=thumb or full,
                url=full,
                page_url=f"https://images.nasa.gov/details-{nasa_id}",
                width=0,
                height=0,
                tags=[str(t) for t in (data.get("keywords") or [])][:8] or [q],
            )
        )
    last = max(1, (total + limit - 1) // limit) if total else page + (1 if items else 0)
    return items, last
