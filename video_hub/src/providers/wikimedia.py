"""维基共享资源公开视频，免 Key。"""

from __future__ import annotations

from src.providers.base import VideoItem, http_error, http_get

API = "https://commons.wikimedia.org/w/api.php"
WIKI_UA = "VideoHub/1.0 (https://commons.wikimedia.org/; videohub@localhost)"


def search(query: str, page: int, per_page: int, *, purity: str = "sfw") -> tuple[list[VideoItem], bool]:
    del purity
    q = (query or "short film").strip()
    offset = (max(1, page) - 1) * per_page
    try:
        resp = http_get(
            API,
            params={
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrsearch": f"filetype:video {q}",
                "gsrnamespace": "6",
                "gsrlimit": str(min(per_page, 24)),
                "gsroffset": str(offset),
                "prop": "imageinfo|videoinfo",
                "iiprop": "url|size|mime|duration|thumbmime",
                "iiurlwidth": "640",
            },
            headers={"User-Agent": WIKI_UA, "Api-User-Agent": WIKI_UA},
            source="wikimedia",
            timeout=18.0,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise http_error("Wikimedia", exc) from exc

    pages = (payload.get("query") or {}).get("pages") or {}
    items: list[VideoItem] = []
    for row in pages.values() if isinstance(pages, dict) else []:
        info = (row.get("imageinfo") or row.get("videoinfo") or [{}])[0]
        mime = str(info.get("mime") or "")
        url = str(info.get("url") or "")
        if not url or not mime.startswith("video/"):
            continue
        title = str(row.get("title") or "Wikimedia").replace("File:", "")
        thumb = str(info.get("thumburl") or "")
        items.append(
            VideoItem(
                id=str(row.get("pageid") or title),
                source="wikimedia",
                title=title[:120],
                author="Wikimedia Commons",
                thumb=thumb,
                page_url=f"https://commons.wikimedia.org/wiki/{row.get('title') or ''}",
                media_url=url,
                duration=int(info.get("duration") or 0),
                region="foreign",
            )
        )
    has_more = bool((payload.get("continue") or {}).get("gsroffset"))
    return items, has_more
