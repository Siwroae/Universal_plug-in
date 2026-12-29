"""Odysee / LBRY 公开搜索，免 Key。"""

from __future__ import annotations

from src.providers.base import VideoItem, http_error, http_get

APIS = (
    "https://lighthouse.odysee.com/search",
    "https://lighthouse.lbry.com/search",
)


def search(query: str, page: int, per_page: int, *, purity: str = "sfw") -> tuple[list[VideoItem], bool]:
    del purity
    text = (query or "short video").strip()
    start = (max(1, page) - 1) * per_page
    payload: list | dict | None = None
    last_err: Exception | None = None
    for api in APIS:
        try:
            resp = http_get(
                api,
                params={"s": text, "size": min(per_page, 24), "from": start},
                source="odysee",
                timeout=16.0,
            )
            resp.raise_for_status()
            payload = resp.json()
            last_err = None
            break
        except Exception as exc:
            last_err = exc
            continue
    if last_err and payload is None:
        raise http_error("Odysee", last_err) from last_err

    rows = payload if isinstance(payload, list) else (payload or {}).get("items") or []
    items: list[VideoItem] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        claim = str(row.get("claimId") or row.get("claim_id") or "")
        name = str(row.get("name") or row.get("claim_name") or "")
        if not claim or not name:
            continue
        value = row.get("value") or {}
        stream = value.get("stream") if isinstance(value, dict) else {}
        meta = (stream or {}).get("metadata") if isinstance(stream, dict) else {}
        if not isinstance(meta, dict):
            meta = {}
        title = str(row.get("title") or meta.get("title") or name)
        author = str(row.get("channel") or row.get("channel_name") or "")
        thumb = ""
        thumb_obj = meta.get("thumbnail") if isinstance(meta.get("thumbnail"), dict) else {}
        if isinstance(thumb_obj, dict):
            thumb = str(thumb_obj.get("url") or "")
        thumb = thumb or str(row.get("thumbnail_url") or row.get("thumbnail") or "")
        items.append(
            VideoItem(
                id=claim,
                source="odysee",
                title=title[:120],
                author=author,
                thumb=thumb,
                page_url=f"https://odysee.com/{name}:{claim}",
                embed_url=f"https://odysee.com/$/embed/{name}/{claim}",
                duration=int(meta.get("duration") or row.get("duration") or 0),
                region="foreign",
            )
        )
    has_more = len(items) >= per_page
    return items, has_more
