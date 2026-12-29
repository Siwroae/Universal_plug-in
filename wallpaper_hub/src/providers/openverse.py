"""Openverse 知识共享图库，免 Key。"""

from __future__ import annotations

from src.providers.base import APP_UA, CC0_URL, ProviderError, WallpaperItem, host_allowed, http_get

API = "https://api.openverse.org/v1/images"


def search(query: str, page: int = 1, limit: int = 24, purity: str = "sfw") -> tuple[list[WallpaperItem], int]:
    q = (query or "wallpaper").strip()
    params = {
        "q": q,
        "page": max(1, page),
        "page_size": min(20, limit),
        "license": "cc0",
        "mature": "false",
    }
    try:
        resp = http_get(
            API,
            params=params,
            headers={"User-Agent": APP_UA},
            timeout=7,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise ProviderError(f"Openverse 失败: {exc}") from exc

    rows = payload.get("results") or []
    items: list[WallpaperItem] = []
    for row in rows:
        url = str(row.get("url") or "")
        thumb = str(row.get("thumbnail") or url)
        if not url or not host_allowed(url):
            continue
        if thumb and not host_allowed(thumb):
            thumb = url if host_allowed(url) else ""
        if not thumb:
            continue
        title = str(row.get("title") or row.get("id") or "Openverse")
        mature = bool(row.get("mature") or row.get("unstable__sensitivity"))
        if mature or row.get("license") != "cc0" or not row.get("foreign_landing_url"):
            continue
        author = str(row.get("creator") or "")
        items.append(
            WallpaperItem(
                id=str(row.get("id") or title),
                source="openverse",
                title=title[:80],
                thumb=thumb,
                url=url,
                page_url=str(row.get("foreign_landing_url") or url),
                width=int(row.get("width") or 0),
                height=int(row.get("height") or 0),
                tags=[t.get("name") if isinstance(t, dict) else str(t) for t in (row.get("tags") or [])][:8],
                nsfw=mature,
                origin=str(row.get("source") or row.get("provider") or "openverse"),
                author=author, license="CC0", license_url=CC0_URL,
                attribution=str(row.get("attribution") or " · ".join(filter(None, [title, author, "CC0"]))),
            )
        )
    count = int(payload.get("page_count") or 1)
    return items, max(1, count)
