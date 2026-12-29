"""克利夫兰博物馆公开接口，免 Key。"""

from __future__ import annotations

from src.providers.base import CC0_URL, ProviderError, WallpaperItem, http_get

API = "https://openaccess-api.clevelandart.org/api/artworks/"


def search(query: str, page: int = 1, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    q = (query or "landscape").strip()
    limit = min(20, limit)
    skip = (max(1, page) - 1) * limit
    params = {
        "q": q,
        "has_image": "1",
        "cc0": "",
        "limit": str(min(20, limit)),
        "skip": str(skip),
    }
    try:
        resp = http_get(API, params=params, timeout=7)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise ProviderError(f"克利夫兰博物馆 失败: {exc}") from exc

    items: list[WallpaperItem] = []
    for row in payload.get("data") or []:
        if row.get("share_license_status") != "CC0":
            continue
        images = row.get("images") or {}
        web = images.get("web") or {}
        print_img = images.get("print") or {}
        url = str(print_img.get("url") or web.get("url") or "")
        thumb = str(web.get("url") or url)
        if not url:
            continue
        title = str(row.get("title") or "Cleveland Museum")
        author = ", ".join(c["description"] for c in row.get("creators") or [] if c.get("description"))
        original = print_img if print_img.get("url") else web
        items.append(
            WallpaperItem(
                id=str(row.get("id") or title),
                source="cleveland",
                title=title[:80],
                thumb=thumb,
                url=url,
                page_url=str(row.get("url") or url),
                width=int(original.get("width") or 0),
                height=int(original.get("height") or 0),
                tags=[str(row["type"])] if row.get("type") else [],
                author=author, license="CC0", license_url=CC0_URL,
                attribution=" · ".join(filter(None, [author, title, "Cleveland Museum of Art"])),
            )
        )
    total = int((payload.get("info") or {}).get("total") or 0)
    last = max(1, (total + limit - 1) // limit) if total else page
    return items, last
