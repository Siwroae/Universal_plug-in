"""Anime-Pictures 动漫图，免 Key。"""

from __future__ import annotations

from src.core.filter import normalize_purity
from src.providers.base import WallpaperItem, http_error, http_get

API = "https://api.anime-pictures.net/api/v3/posts"


def search(query: str, page: int = 1, limit: int = 24, purity: str = "sfw") -> tuple[list[WallpaperItem], int]:
    mode = normalize_purity(purity)
    q = (query or "").strip()
    params = {
        "page": str(max(0, page - 1)),
        "posts_per_page": str(limit),
        "lang": "en",
    }
    if q and q.lower() not in {"wallpaper", "wallpapers"}:
        params["search_tag"] = q.replace(" ", "_")
    headers = {
        "Accept": "application/json",
        "Referer": "https://anime-pictures.net/",
        "Origin": "https://anime-pictures.net",
    }
    try:
        resp = http_get(API, params=params, headers=headers)
        if resp.status_code == 403:
            resp = http_get("https://anime-pictures.net/api/v3/posts", params=params, headers=headers)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise http_error("Anime-Pictures", exc) from exc

    rows = payload.get("posts") or payload.get("pictures") or []
    items: list[WallpaperItem] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        md5 = str(row.get("md5") or "")
        ext = str(row.get("ext") or "jpg").lstrip(".")
        if not md5:
            continue
        erotics = int(row.get("erotics") or 0)
        nsfw = erotics > 0
        if mode == "sfw" and nsfw:
            continue
        if mode == "nsfw" and not nsfw:
            continue
        prefix = md5[:3]
        thumb = f"https://opreviews.anime-pictures.net/{prefix}/{md5}_lp.{ext}"
        url = f"https://oimages.anime-pictures.net/{prefix}/{md5}.{ext}"
        tags = []
        for key in ("tags_copy", "tags"):
            raw = row.get(key)
            if isinstance(raw, list):
                tags = [str(t.get("tag") if isinstance(t, dict) else t) for t in raw][:12]
                break
        items.append(
            WallpaperItem(
                id=str(row.get("id") or md5),
                source="animepictures",
                title=(tags[0] if tags else md5)[:80],
                thumb=thumb,
                url=url,
                page_url=f"https://anime-pictures.net/posts/{row.get('id') or ''}",
                width=int(row.get("width") or 0),
                height=int(row.get("height") or 0),
                tags=tags or [q],
                nsfw=nsfw,
            )
        )
    last = int(payload.get("max_pages") or 0) or (page + (1 if items else 0))
    return items, max(1, last)
