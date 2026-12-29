"""免 Key 的 Booru / Moebooru 接口。"""

from __future__ import annotations

from typing import Any, Callable

from src.core.filter import BOORU_EXCLUDE, BOORU_SFW_EXCLUDE, normalize_purity, rating_is_nsfw
from src.providers.base import ProviderError, WallpaperItem, http_get

RATING = {
    "konachan": {"sfw": "rating:safe", "nsfw": "rating:explicit"},
    "yandere": {"sfw": "rating:safe", "nsfw": "rating:explicit"},
    "safebooru": {"sfw": "rating:safe", "nsfw": "rating:questionable"},
    "tbib": {"sfw": "rating:safe", "nsfw": "rating:explicit"},
    "xbooru": {"sfw": "rating:safe", "nsfw": "rating:explicit"},
}

GEL_SITES = {
    "safebooru": {
        "api": "https://safebooru.org/index.php",
        "view": "https://safebooru.org/index.php?page=post&s=view&id={id}",
    },
    "tbib": {
        "api": "https://tbib.org/index.php",
        "view": "https://tbib.org/index.php?page=post&s=view&id={id}",
        "image_base": "https://tbib.org/images",
        "thumb_base": "https://tbib.org/thumbnails",
    },
    "xbooru": {
        "api": "https://xbooru.com/index.php",
        "view": "https://xbooru.com/index.php?page=post&s=view&id={id}",
    },
}


def _tags(base: str, purity: str, source: str) -> str:
    mode = normalize_purity(purity)
    parts = [p for p in (base or "").split() if p]
    rating = RATING.get(source, {}).get(mode, "")
    if rating:
        parts.append(rating)
    parts.extend(BOORU_EXCLUDE)
    if mode == "sfw":
        parts.extend(BOORU_SFW_EXCLUDE)
    return " ".join(parts)


def _parse_tags(raw: Any) -> list[str]:
    if isinstance(raw, list):
        names = []
        for t in raw:
            if isinstance(t, dict):
                names.append(str(t.get("name") or t.get("tag") or ""))
            else:
                names.append(str(t))
        return [n for n in names if n][:16]
    return [t for t in str(raw or "").split() if t][:16]


def _gel_urls(source: str, row: dict[str, Any]) -> tuple[str, str]:
    url = str(row.get("file_url") or row.get("sample_url") or "")
    thumb = str(row.get("sample_url") or row.get("preview_url") or "")
    image = str(row.get("image") or "")
    directory = str(row.get("directory") or "")
    site = GEL_SITES[source]
    if not url and image and directory and site.get("image_base"):
        url = f"{site['image_base']}/{directory}/{image}"
    if not thumb and image and directory and site.get("thumb_base"):
        stem = image.rsplit(".", 1)[0]
        thumb = f"{site['thumb_base']}/{directory}/thumbnail_{stem}.jpg"
    return url, thumb or url


def gel_style(source: str, query: str, page: int, purity: str, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    site = GEL_SITES[source]
    params = {
        "page": "dapi",
        "s": "post",
        "q": "index",
        "json": "1",
        "limit": str(limit),
        "pid": str(max(0, page - 1)),
        "tags": _tags(query, purity, source),
    }
    try:
        resp = http_get(site["api"], params=params)
        resp.raise_for_status()
        rows = resp.json()
    except Exception as exc:
        raise ProviderError(f"{source} 失败: {exc}") from exc
    if not isinstance(rows, list):
        rows = []
    items: list[WallpaperItem] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        url, thumb = _gel_urls(source, row)
        wid = str(row.get("id") or "")
        tags = _parse_tags(row.get("tags"))
        if not url or not wid:
            continue
        items.append(
            WallpaperItem(
                id=wid,
                source=source,
                title=tags[0] if tags else source,
                thumb=thumb,
                url=url,
                page_url=site["view"].format(id=wid),
                width=int(row.get("width") or 0),
                height=int(row.get("height") or 0),
                tags=tags,
                nsfw=rating_is_nsfw(row.get("rating")),
            )
        )
    last = page + 1 if items else page
    return items, last


def _moebooru(source: str, api: str, page_url: str, query: str, page: int, purity: str, limit: int) -> tuple[list[WallpaperItem], int]:
    tag_sets = [_tags(query, purity, source)]
    simple = " ".join(p for p in ((query or "").split() + [RATING.get(source, {}).get(normalize_purity(purity), "")]) if p)
    if simple and simple not in tag_sets:
        tag_sets.append(simple)
    last_exc: Exception | None = None
    rows: list = []
    for tags in tag_sets:
        params = {
            "limit": str(limit),
            "page": str(max(1, page)),
            "tags": tags,
        }
        try:
            resp = http_get(api, params=params)
            resp.raise_for_status()
            rows = resp.json()
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            continue
    if last_exc and not rows:
        raise ProviderError(f"{source} 失败: {last_exc}") from last_exc
    if not isinstance(rows, list):
        rows = []
    items: list[WallpaperItem] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        url = str(row.get("file_url") or row.get("jpeg_url") or row.get("sample_url") or "")
        if url.startswith("//"):
            url = "https:" + url
        thumb = str(row.get("sample_url") or row.get("preview_url") or url)
        if thumb.startswith("//"):
            thumb = "https:" + thumb
        wid = str(row.get("id") or "")
        tags = _parse_tags(row.get("tags"))
        if not url or not wid:
            continue
        items.append(
            WallpaperItem(
                id=wid,
                source=source,
                title=tags[0] if tags else source,
                thumb=thumb,
                url=url,
                page_url=page_url.format(id=wid),
                width=int(row.get("width") or 0),
                height=int(row.get("height") or 0),
                tags=tags,
                nsfw=rating_is_nsfw(row.get("rating")),
            )
        )
    last = page + 1 if items else page
    return items, last


def konachan(query: str, page: int, purity: str, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    last: Exception | None = None
    for api, view in (
        ("https://konachan.net/post.json", "https://konachan.net/post/show/{id}"),
        ("https://konachan.com/post.json", "https://konachan.com/post/show/{id}"),
    ):
        try:
            return _moebooru("konachan", api, view, query, page, purity, limit)
        except Exception as exc:
            last = exc
            continue
    raise last or ProviderError("konachan 失败")


def yandere(query: str, page: int, purity: str, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    return _moebooru(
        "yandere",
        "https://yande.re/post.json",
        "https://yande.re/post/show/{id}",
        query,
        page,
        purity,
        limit,
    )


def safebooru(query: str, page: int, purity: str, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    return gel_style("safebooru", query, page, purity, limit)


def tbib(query: str, page: int, purity: str, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    return gel_style("tbib", query, page, purity, limit)


def xbooru(query: str, page: int, purity: str, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    return gel_style("xbooru", query, page, purity, limit)


SEARCHERS: dict[str, Callable[..., tuple[list[WallpaperItem], int]]] = {
    "konachan": konachan,
    "yandere": yandere,
    "safebooru": safebooru,
    "tbib": tbib,
    "xbooru": xbooru,
}


def search(source: str, query: str, page: int, purity: str, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    fn = SEARCHERS.get(source)
    if not fn:
        raise ProviderError(f"未知图源: {source}")
    return fn(query, page, purity, limit)
