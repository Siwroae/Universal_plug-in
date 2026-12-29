"""Peapix 必应每日壁纸，免 Key。"""

from __future__ import annotations

import httpx

from src.providers.base import ProviderError, WallpaperItem, http_get

API = "https://peapix.com/bing/feed"
COUNTRIES = ("us", "cn")


def search(page: int = 1) -> tuple[list[WallpaperItem], int]:
    """Peapix 只给最近 7 天的必应每日图，忽略 page 参数。"""
    if max(1, page) > 1:
        return [], 1

    rows: list[dict] = []
    last_exc: Exception | None = None
    for country in COUNTRIES:
        try:
            resp = http_get(API, params={"country": country}, timeout=8.0)
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            last_exc = exc
            # 网络层直接失败时换国家也没用，早点交给聚合器跳过
            if isinstance(exc, httpx.TransportError):
                break
            continue
        if isinstance(payload, list) and payload:
            rows = [row for row in payload if isinstance(row, dict)]
            break
    if not rows:
        raise ProviderError(f"Peapix 必应每日 失败: {last_exc or '返回为空'}")

    items: list[WallpaperItem] = []
    for row in rows:
        url = str(row.get("fullUrl") or row.get("imageUrl") or "").strip()
        if not url:
            continue
        page_url = str(row.get("pageUrl") or "https://peapix.com/bing").strip()
        ident = page_url.rstrip("/").rsplit("/", 1)[-1] or url
        title = str(row.get("title") or row.get("copyright") or "必应每日").strip()
        thumb = str(row.get("thumbUrl") or url).strip() or url
        items.append(
            WallpaperItem(
                id=ident,
                source="peapix",
                title=title[:100],
                thumb=thumb,
                url=url,
                page_url=page_url,
                width=1920,
                height=1080,
                tags=["必应每日"],
            )
        )
    return items, 1
