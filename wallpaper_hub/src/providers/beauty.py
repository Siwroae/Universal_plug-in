"""美女人像：360 美女分类 + Wallhaven 人物分区。"""

from __future__ import annotations

from src.core.filter import normalize_purity
from src.providers import sohu360, wallhaven
from src.providers.base import WallpaperItem


def search(query: str, page: int = 1, limit: int = 24, purity: str = "sfw", api_key: str = "") -> tuple[list[WallpaperItem], int]:
    q = (query or "").strip()
    mode = normalize_purity(purity)
    items: list[WallpaperItem] = []
    last = 1

    # 具体分类不能混入 360 美女总榜，否则人体、内衣等栏目会被无关图占满并滤成空页。
    if not q:
        try:
            rows, last360 = sohu360.by_category("6", page=page, count=limit)
            items.extend(rows)
            last = max(last, last360)
        except Exception:
            pass

    if q:
        rows, last_wh = wallhaven.search(
            q,
            page=page,
            purity=mode,
            sorting="relevance",
            categories="001",
            atleast="1280x720",
            api_key=api_key,
        )
        for item in rows:
            item.source = "beauty"
        return rows, max(1, last_wh)

    wh_q = "girl"
    try:
        rows, last_wh = wallhaven.search(
            wh_q,
            page=page,
            purity=mode,
            sorting="relevance" if q else "toplist",
            categories="001",
            atleast="1280x720",
            api_key=api_key,
        )
        items.extend(rows)
        last = max(last, last_wh)
    except Exception:
        pass

    if not q:
        try:
            extra, last2 = wallhaven.search(
                "woman",
                page=page,
                purity=mode,
                sorting="toplist",
                categories="001",
                atleast="1280x720",
                api_key=api_key,
            )
            items.extend(extra)
            last = max(last, last2)
        except Exception:
            pass

    seen: set[str] = set()
    unique: list[WallpaperItem] = []
    for item in items:
        key = f"{item.source}:{item.id}"
        if key in seen:
            continue
        seen.add(key)
        item.source = "beauty"
        unique.append(item)
    return unique, max(1, last)
