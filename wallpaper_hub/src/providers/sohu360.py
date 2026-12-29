"""360 壁纸公开接口（国内）。"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from src.providers.base import ProviderError, WallpaperItem, http_get

BASES = (
    "http://cdn.apc.360.cn/index.php",
    "http://wallpaper.apc.360.cn/index.php",
)


def _pick_url(row: dict[str, Any]) -> tuple[str, str]:
    url = str(row.get("url") or row.get("img_1024_768") or "")
    thumb = str(
        row.get("url_thumb")
        or row.get("img_1024_768")
        or row.get("img_960_540")
        or url
    )
    return url, thumb


def _parse_list(payload: Any) -> list[WallpaperItem]:
    data = payload.get("data") if isinstance(payload, dict) else None
    rows = data if isinstance(data, list) else []
    items: list[WallpaperItem] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        url, thumb = _pick_url(row)
        if not url:
            continue
        wid = str(row.get("id") or row.get("pid") or url)
        title = str(row.get("title") or row.get("utag") or row.get("tag") or row.get("class") or "")
        raw_tags: list[str] = []
        for key in ("tag", "utag", "class"):
            raw_tags.extend(
                str(row.get(key) or "").replace("/", ",").replace(" ", ",").split(",")
            )
        tags = list(dict.fromkeys(t.strip() for t in raw_tags if t.strip()))
        width = int(str(row.get("width") or "0") or 0)
        height = int(str(row.get("height") or "0") or 0)
        if not width:
            res = str(row.get("resolution") or "")
            if "x" in res.lower():
                parts = res.lower().split("x")
                try:
                    width, height = int(parts[0]), int(parts[1])
                except Exception:
                    pass
        items.append(
            WallpaperItem(
                id=wid,
                source="360",
                title=title,
                thumb=thumb,
                url=url,
                page_url=f"https://image.so.com/i?q={quote(title[:40])}" if title else "",
                width=width,
                height=height,
                tags=tags,
            )
        )
    return items


def _request(params: dict[str, Any]) -> dict[str, Any]:
    last_error: Exception | None = None
    for base in BASES:
        try:
            resp = http_get(base, params=params, timeout=8)
            resp.raise_for_status()
            payload = resp.json()
            if isinstance(payload, dict):
                return payload
        except Exception as exc:
            last_error = exc
    raise ProviderError(f"360 请求失败: {last_error}")


def search(keyword: str, page: int = 1, count: int = 24, cid: str = "6") -> tuple[list[WallpaperItem], int]:
    text = (keyword or "").strip()
    if not text:
        return by_category(cid or "6", page=page, count=count)
    start = max(0, (max(1, page) - 1) * count)
    last_error: Exception | None = None
    searched = False
    for cname, action in (("WallPaper", "search"), ("WallPaperAndroid", "search")):
        try:
            payload = _request(
                {
                    "c": cname,
                    "a": action,
                    "kw": text,
                    "start": start,
                    "count": count,
                }
            )
            items = _parse_list(payload)
            if items:
                total = int(payload.get("total") or 0)
                last = (total + count - 1) // count if total else page + 1
                return items, max(1, last)
            searched = True
        except Exception as exc:
            last_error = exc
    if not searched and last_error is not None:
        raise ProviderError(f"360 关键词搜索失败: {last_error}") from last_error
    return [], max(1, page)


def by_category(cid: str, page: int = 1, count: int = 24) -> tuple[list[WallpaperItem], int]:
    start = max(0, (max(1, page) - 1) * count)
    payload = _request(
        {
            "c": "WallPaper",
            "a": "getAppsByCategory",
            "cid": cid or "6",
            "start": start,
            "count": count,
        }
    )
    items = _parse_list(payload)
    if not items:
        payload = _request(
            {
                "c": "WallPaperAndroid",
                "a": "getAppsByCategory",
                "cid": cid or "6",
                "start": start,
                "count": count,
            }
        )
        items = _parse_list(payload)
    total = int(payload.get("total") or 0)
    last = max(1, (total + count - 1) // count) if total else (page if not items else page + 1)
    return items, last
