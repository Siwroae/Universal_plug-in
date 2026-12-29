"""Wallhaven 公开搜索 API。"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from src.core.filter import normalize_purity
from src.providers.base import ProviderError, WallpaperItem, http_get

API = "https://wallhaven.cc/api/v1/search"

PURITY_MAP = {
    "sfw": "100",
    # 成人模式同时包含 Wallhaven 的 sketchy 与 NSFW，否则大量敏感图会被纯 NSFW 档漏掉。
    "nsfw": "011",
}

# 搜索接口不带标签，未成年内容要在检索式里排除，不能等本地过滤。
_NSFW_EXCLUDE = ("-loli", "-shota", "-child", "-underage", "-lolicon", "-shotacon")


def _query(text: str, mode: str) -> str:
    query = (text or "").strip()
    if mode != "nsfw":
        return query
    present = set(query.split())
    extra = [term for term in _NSFW_EXCLUDE if term not in present]
    return f"{query} {' '.join(extra)}".strip()


def search(
    query: str,
    page: int = 1,
    purity: str = "sfw",
    api_key: str = "",
    sorting: str = "relevance",
    categories: str = "101",
    atleast: str = "1280x720",
    ratios: str = "",
) -> tuple[list[WallpaperItem], int]:
    mode = normalize_purity(purity)
    params: dict[str, Any] = {
        "q": _query(query, mode),
        "page": max(1, page),
        "categories": categories or "101",
        "purity": PURITY_MAP.get(mode, "100"),
        "sorting": sorting if query else "toplist",
        "order": "desc",
    }
    if atleast:
        params["atleast"] = atleast
    if ratios:
        params["ratios"] = ratios
    if not query:
        params["sorting"] = "toplist"
        params["topRange"] = "1M"
    headers = {}
    if api_key:
        headers["X-API-Key"] = api_key
    try:
        resp = http_get(API, params=params, headers=headers or None)
        if resp.status_code in {401, 403} and mode == "nsfw":
            if api_key:
                raise ProviderError("Wallhaven 拒绝访问敏感内容，请确认 API Key 有效且账号已开启 NSFW")
            raise ProviderError("Wallhaven 敏感内容需要在设置中填写 API Key")
        resp.raise_for_status()
        payload = resp.json()
    except ProviderError:
        raise
    except Exception as exc:
        raise ProviderError(f"Wallhaven 请求失败: {exc}") from exc

    items: list[WallpaperItem] = []
    for row in payload.get("data") or []:
        thumbs = row.get("thumbs") or {}
        raw_tags = row.get("tags") or []
        tag_names = [str(t.get("name") or "").strip() if isinstance(t, dict) else t.strip()
                     for t in raw_tags if isinstance(t, (dict, str))]
        tags = [t for t in tag_names if t]
        item = WallpaperItem(
            id=str(row.get("id") or ""),
            source="wallhaven",
            title=str(row.get("title") or ""),
            # large/small 是固定比例裁切，栅格按原图比例展示时会只剩中间一块。
            # original 保留完整画幅；大图预览仍走原图地址。
            thumb=thumbs.get("original") or thumbs.get("large") or thumbs.get("small") or "",
            url=(row.get("path") or ""),
            page_url=row.get("url") or "",
            width=int(row.get("dimension_x") or 0),
            height=int(row.get("dimension_y") or 0),
            tags=tags,
            nsfw=str(row.get("purity") or "") in {"nsfw", "sketchy"},
        )
        if item.id and item.url:
            items.append(item)
    meta = payload.get("meta") or {}
    last = int(meta.get("last_page") or 1)
    if mode == "nsfw" and not api_key and not items:
        raise ProviderError("Wallhaven 敏感内容需要在设置中填写 API Key")
    return items, last


def auth_headers(url: str, headers: dict[str, str] | None = None) -> dict[str, str]:
    """NSFW 原图和缩略图同样要带 API Key，否则图床会拒绝访问。"""
    merged = dict(headers or {})
    host = (urlparse(url).hostname or "").lower()
    if not host.endswith("wallhaven.cc"):
        return merged
    from src.core.config import load_config

    key = str(load_config().get("wallhaven_api_key") or "").strip()
    if key:
        merged["X-API-Key"] = key
    return merged
