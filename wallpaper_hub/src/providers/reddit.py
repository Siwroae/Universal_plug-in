"""Reddit 壁纸区公开 JSON，免 Key。安全 / 成人分区请求。"""

from __future__ import annotations

import time

from src.core.filter import normalize_purity
from src.providers.base import USER_AGENT, WallpaperItem, host_allowed, http_error, http_get

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
SFW_SUBS = ("wallpaper", "wallpapers", "EarthPorn")
NSFW_SUBS = ("NSFW_Wallpapers", "SexyWallpapers")
HOSTS = ("https://www.reddit.com",)


def search(query: str, page: int = 1, limit: int = 24, purity: str = "sfw") -> tuple[list[WallpaperItem], int]:
    mode = normalize_purity(purity)
    subs = NSFW_SUBS if mode == "nsfw" else SFW_SUBS
    q = (query or "").strip()
    include_over_18 = "1" if mode == "nsfw" else "0"
    last_error: Exception | None = None
    payload: dict = {}
    for host in HOSTS:
        for sub in subs[:2]:
            try:
                if q:
                    resp = http_get(
                        f"{host}/r/{sub}/search.json",
                        params={
                            "q": q,
                            "restrict_sr": "1",
                            "sort": "relevance",
                            "limit": str(limit),
                            "include_over_18": include_over_18,
                        },
                        headers=HEADERS,
                    )
                else:
                    resp = http_get(
                        f"{host}/r/{sub}.json",
                        params={"limit": str(limit), "raw_json": "1"},
                        headers=HEADERS,
                    )
                if not q and resp.status_code == 403:
                    time.sleep(0.8)
                    resp = http_get(
                        f"{host}/r/{sub}.json",
                        params={"limit": str(limit), "raw_json": "1"},
                        headers=HEADERS,
                    )
                if resp.status_code >= 400:
                    last_error = RuntimeError(f"HTTP {resp.status_code}")
                    continue
                ctype = (resp.headers.get("content-type") or "").lower()
                if "json" not in ctype:
                    last_error = RuntimeError("Reddit 返回了网页而不是接口数据")
                    continue
                payload = resp.json()
                if not isinstance(payload, dict) or "data" not in payload:
                    last_error = RuntimeError("Reddit 数据无效")
                    continue
                last_error = None
                break
            except Exception as exc:
                last_error = exc
                continue
        if payload:
            break
    if last_error and not payload:
        raise http_error("Reddit", last_error) from last_error

    children = ((payload.get("data") or {}).get("children") or [])
    start = (max(1, page) - 1) * limit
    slice_rows = children[start : start + limit]
    items: list[WallpaperItem] = []
    for child in slice_rows:
        row = child.get("data") or {}
        nsfw = bool(row.get("over_18"))
        if mode == "sfw" and nsfw:
            continue
        if mode == "nsfw" and not nsfw:
            continue
        url = str(row.get("url") or "").replace("&amp;", "&")
        if url.endswith("/"):
            continue
        preview = ((row.get("preview") or {}).get("images") or [{}])[0]
        source = preview.get("source") or {}
        full = str(source.get("url") or url).replace("&amp;", "&")
        if not any(full.lower().split("?")[0].endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp")):
            if "i.redd.it" not in full and "imgur.com" not in full:
                continue
        if not host_allowed(full):
            continue
        thumb = str((((preview.get("resolutions") or [{}])[-1]).get("url") or full)).replace("&amp;", "&")
        width = int(source.get("width") or 0)
        height = int(source.get("height") or 0)
        title = str(row.get("title") or "")
        flair = str(row.get("link_flair_text") or "").strip()
        items.append(
            WallpaperItem(
                id=str(row.get("id") or title),
                source="reddit",
                title=title,
                thumb=thumb,
                url=full,
                page_url="https://www.reddit.com" + str(row.get("permalink") or ""),
                width=width,
                height=height,
                tags=[flair] if flair else [],
                nsfw=nsfw,
            )
        )
    last = page + (1 if len(children) > start + limit else 0)
    return items, max(1, last)
