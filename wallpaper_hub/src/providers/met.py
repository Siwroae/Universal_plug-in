"""大都会艺术博物馆开放藏品，免 Key。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any

from src.providers.base import CC0_URL, ProviderError, WallpaperItem, http_get

# 注意：旧的 /public/collection/v1/search 已于 2026-10 停用（410），必须用 v1.1
SEARCH_API = "https://collectionapi.metmuseum.org/public/collection/v1.1/search"
OBJECT_API = "https://collectionapi.metmuseum.org/public/collection/v1/objects/{object_id}"
DETAIL_TIMEOUT = 4.0
_details = ThreadPoolExecutor(max_workers=5, thread_name_prefix="met-detail")


def _fetch_object(object_id: int) -> dict[str, Any] | None:
    """非公版或无图时跳过；网络错误由本页汇总处理。"""
    resp = http_get(OBJECT_API.format(object_id=object_id), timeout=DETAIL_TIMEOUT)
    resp.raise_for_status()
    payload = resp.json()
    if not isinstance(payload, dict):
        return None
    if payload.get("isPublicDomain") is not True:
        return None
    if not str(payload.get("primaryImage") or "").strip():
        return None
    return payload


def _to_item(obj: dict[str, Any]) -> WallpaperItem:
    url = str(obj.get("primaryImage") or "").strip()
    thumb = str(obj.get("primaryImageSmall") or "").strip() or url
    title = str(obj.get("title") or "").strip() or "大都会博物馆藏品"
    artist = str(obj.get("artistDisplayName") or "").strip()
    tags = [t["term"] for t in obj.get("tags") or [] if t.get("term")]
    if obj.get("classification"):
        tags.append(obj["classification"])
    # 藏品原图横竖都有、尺寸不一，这里不猜宽高（保持 0），尺寸筛选按实际情况处理
    return WallpaperItem(
        id=str(obj.get("objectID") or url),
        source="met",
        title=title[:100],
        thumb=thumb,
        url=url,
        page_url=str(obj.get("objectURL") or "https://www.metmuseum.org/"),
        tags=tags,
        author=artist, license="CC0", license_url=CC0_URL,
        attribution=" · ".join(filter(None, [artist, title, "The Metropolitan Museum of Art"])),
    )


def search(query: str = "landscape", page: int = 1, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    q = (query or "landscape").strip() or "landscape"
    current = max(1, page)
    per = max(1, min(10, limit))
    params = {
        "q": q,
        "hasImages": "true",
        "limit": str(per),
        "offset": str((current - 1) * per),
    }
    try:
        resp = http_get(SEARCH_API, params=params, timeout=5.0)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise ProviderError(f"大都会博物馆 失败: {exc}") from exc

    data = payload if isinstance(payload, dict) else {}
    ids: list[int] = []
    for raw in data.get("objectIDs") or []:
        try:
            ids.append(int(raw))
        except (TypeError, ValueError):
            continue
        if len(ids) >= per:
            break
    total = int(data.get("total") or 0)
    last = max(1, (total + per - 1) // per) if total else current
    if not ids:
        return [], last

    items: list[WallpaperItem] = []
    futures = [_details.submit(_fetch_object, i) for i in ids]
    done, pending = wait(futures, timeout=DETAIL_TIMEOUT)
    for fut in pending:
        fut.cancel()
    if not done:
        raise TimeoutError("Met 详情超时")
    if all(f.exception() for f in done):
        next(iter(done)).result()
    for fut in futures:
        if fut in done and not fut.exception() and (obj := fut.result()):
            items.append(_to_item(obj))
    return items, last
