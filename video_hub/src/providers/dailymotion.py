"""Dailymotion 公开搜索 API。"""

from __future__ import annotations

from src.providers.base import VideoItem, http_error, http_get


def search(
    query: str,
    page: int,
    per_page: int,
    *,
    purity: str = "sfw",
    sort: str = "",
) -> tuple[list[VideoItem], bool]:
    text = (query or "shorts").strip()
    if text in {"short", "short video"}:
        text = "shorts"
    resolved_sort = sort or ("trending" if text in {"shorts", "#shorts", "viral short", "viral shorts"} else "relevance")
    try:
        resp = http_get(
            "https://api.dailymotion.com/videos",
            params={
                "search": text,
                "fields": "id,title,thumbnail_360_url,url,duration,owner.screenname,explicit",
                "shorter_than": 60,
                "limit": min(per_page, 24),
                "page": max(1, page),
                "sort": resolved_sort,
            },
            source="dailymotion",
            timeout=16.0,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise http_error("Dailymotion", exc) from exc

    items: list[VideoItem] = []
    for row in payload.get("list") or []:
        if purity != "nsfw" and bool(row.get("explicit")):
            continue
        vid = str(row.get("id") or "")
        if not vid:
            continue
        items.append(
            VideoItem(
                id=vid,
                source="dailymotion",
                title=str(row.get("title") or vid),
                author=str(row.get("owner.screenname") or ""),
                thumb=str(row.get("thumbnail_360_url") or ""),
                page_url=str(row.get("url") or f"https://www.dailymotion.com/video/{vid}"),
                embed_url=f"https://www.dailymotion.com/embed/video/{vid}?autoplay=1",
                duration=int(row.get("duration") or 0),
                region="foreign",
            )
        )
    total = int(payload.get("total") or 0)
    limit = min(per_page, 24)
    has_more = bool(payload.get("has_more")) or (bool(total) and total > page * limit)
    return items, has_more
