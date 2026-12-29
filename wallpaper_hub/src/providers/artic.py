"""芝加哥艺术博物馆公开接口，免 Key。"""

from __future__ import annotations

from src.providers.base import CC0_URL, ProviderError, WallpaperItem, http_get

API = "https://api.artic.edu/api/v1/artworks/search"
IIIF = "https://www.artic.edu/iiif/2/{image_id}/full/{size},/0/default.jpg"


def search(query: str, page: int = 1, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    q = (query or "landscape").strip()
    params = {
        "q": q,
        "page": max(1, page),
        "limit": min(20, limit),
        "query[term][is_public_domain]": "true",
        "fields": "id,title,image_id,thumbnail,artist_title,date_display,is_public_domain,subject_titles,artwork_type_title",
    }
    try:
        resp = http_get(API, params=params, timeout=7)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise ProviderError(f"艺术博物馆 失败: {exc}") from exc

    items: list[WallpaperItem] = []
    for row in payload.get("data") or []:
        image_id = str(row.get("image_id") or "")
        if not image_id or row.get("is_public_domain") is not True:
            continue
        thumb_info = row.get("thumbnail") or {}
        width = int(thumb_info.get("width") or 0)
        height = int(thumb_info.get("height") or 0)
        author = str(row.get("artist_title") or "")
        size = min(width or 1686, 1686)
        title = str(row.get("title") or row.get("artist_title") or "Art Institute")
        items.append(
            WallpaperItem(
                id=str(row.get("id") or image_id),
                source="artic",
                title=title[:80],
                thumb=IIIF.format(image_id=image_id, size=400),
                url=IIIF.format(image_id=image_id, size=size),
                page_url=f"https://www.artic.edu/artworks/{row.get('id') or ''}",
                width=size if width else 0,
                height=round(height * size / width) if width else 0,
                tags=[str(t) for t in [*(row.get("subject_titles") or []), row.get("artwork_type_title")] if t],
                author=author, license="CC0", license_url=CC0_URL,
                attribution=" · ".join(filter(None, [author, title, row.get("date_display"), "The Art Institute of Chicago"])),
            )
        )
    pag = payload.get("pagination") or {}
    last = int(pag.get("total_pages") or 1)
    return items, max(1, last)
