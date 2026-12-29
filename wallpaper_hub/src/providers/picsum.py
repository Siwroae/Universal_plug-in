"""Picsum 免费摄影图库，免 Key。"""

from __future__ import annotations

from src.providers.base import ProviderError, WallpaperItem, http_get

API = "https://picsum.photos/v2/list"
# 不要用 download_url，原始图片可达 5000px，改按壁纸尺寸取图
FULL_URL = "https://picsum.photos/id/{id}/1920/1080"
THUMB_URL = "https://picsum.photos/id/{id}/400/225"


def search(page: int = 1, limit: int = 24) -> tuple[list[WallpaperItem], int]:
    current = max(1, page)
    per = max(1, min(100, limit))
    try:
        resp = http_get(API, params={"page": current, "limit": per}, timeout=15.0)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise ProviderError(f"Picsum 免费图库 失败: {exc}") from exc

    rows = [row for row in payload if isinstance(row, dict)] if isinstance(payload, list) else []
    items: list[WallpaperItem] = []
    for row in rows:
        ident = str(row.get("id") or "").strip()
        if not ident:
            continue
        author = str(row.get("author") or "").strip()
        title = f"Picsum #{ident}" + (f" · {author}" if author else "")
        items.append(
            WallpaperItem(
                id=ident,
                source="picsum",
                title=title[:100],
                thumb=THUMB_URL.format(id=ident),
                url=FULL_URL.format(id=ident),
                page_url=f"https://picsum.photos/id/{ident}",
                width=1920,
                height=1080,
                tags=["免费摄影"],
            )
        )
    # 接口越界返回空数组，据此判断是否还有下一页
    last = current + 1 if len(rows) >= per else current
    return items, max(1, last)
