"""PeerTube：Sepia Search 公开索引。"""

from __future__ import annotations

from urllib.parse import urlparse

from src.providers.base import VideoItem, http_error, http_get

API = "https://sepiasearch.org/api/v1/search/videos"


def search(query: str, page: int, per_page: int, *, purity: str = "sfw") -> tuple[list[VideoItem], bool]:
    start = (max(1, page) - 1) * per_page
    try:
        resp = http_get(
            API,
            params={
                "search": (query or "short").strip(),
                "count": min(per_page, 24),
                "start": start,
                "nsfw": "both" if purity == "nsfw" else "false",
                "sort": "-match",
                "durationMin": 1,
                "durationMax": 60,
            },
            source="peertube",
            timeout=16.0,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise http_error("PeerTube", exc) from exc

    items: list[VideoItem] = []
    for row in payload.get("data") or []:
        vid = str(row.get("uuid") or row.get("id") or "")
        if not vid:
            continue
        account = row.get("account") or {}
        host = urlparse(str(row.get("url") or "")).netloc
        embed = str(row.get("embedUrl") or "")
        if not embed and host and vid:
            embed = f"https://{host}/videos/embed/{vid}"
        items.append(
            VideoItem(
                id=vid,
                source="peertube",
                title=str(row.get("name") or vid),
                author=str(account.get("displayName") or account.get("name") or ""),
                thumb=str(row.get("thumbnailUrl") or row.get("previewUrl") or ""),
                page_url=str(row.get("url") or embed),
                embed_url=embed,
                duration=int(row.get("duration") or 0),
                region="foreign",
            )
        )
    total = int(payload.get("total") or 0)
    raw_count = len(payload.get("data") or [])
    has_more = bool(total) and start + raw_count < total
    return items, has_more
