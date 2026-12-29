"""Internet Archive 公开影片检索，免 Key。"""

from __future__ import annotations

from src.providers.base import VideoItem, http_error, http_get

API = "https://archive.org/advancedsearch.php"


def _seconds(value: object) -> int:
    if isinstance(value, (int, float)):
        return max(0, int(value))
    if isinstance(value, list):
        return _seconds(value[0]) if value else 0
    text = str(value or "").strip()
    if not text:
        return 0
    if text.replace(".", "", 1).isdigit():
        return max(0, int(float(text)))
    parts = text.split(":")
    if len(parts) in {2, 3} and all(part.isdigit() for part in parts):
        nums = [int(part) for part in parts]
        if len(nums) == 2:
            return nums[0] * 60 + nums[1]
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    return 0


def search(query: str, page: int, per_page: int, *, purity: str = "sfw") -> tuple[list[VideoItem], bool]:
    del purity
    text = (query or "short film").strip()
    try:
        resp = http_get(
            API,
            params={
                "q": f"({text}) AND mediatype:(movies) AND length:[1 TO 60]",
                "fl[]": ["identifier", "title", "creator", "length", "runtime"],
                "output": "json",
                "rows": min(per_page, 24),
                "page": max(1, page),
                "sort[]": "downloads desc",
            },
            source="archive",
            timeout=18.0,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise http_error("Internet Archive", exc) from exc

    response = payload.get("response") or {}
    rows = response.get("docs") or []
    total = int(response.get("numFound") or 0)
    items: list[VideoItem] = []
    for row in rows:
        ident = str(row.get("identifier") or "")
        if not ident:
            continue
        title = str(row.get("title") or ident)
        creator = row.get("creator")
        if isinstance(creator, list):
            author = str(creator[0] if creator else "")
        else:
            author = str(creator or "")
        items.append(
            VideoItem(
                id=ident,
                source="archive",
                title=title[:120],
                author=author,
                thumb=f"https://archive.org/services/img/{ident}",
                page_url=f"https://archive.org/details/{ident}",
                embed_url=f"https://archive.org/embed/{ident}",
                duration=_seconds(row.get("length") or row.get("runtime")),
                region="foreign",
            )
        )
    has_more = bool(total) and page * min(per_page, 24) < total
    return items, has_more
