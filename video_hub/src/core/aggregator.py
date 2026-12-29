"""多平台短视频聚合。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable

from src.core.categories import bilibili_query, category_query, get_category
from src.core.config import BROWSE_SOURCES, DEFAULT_MAX_DURATION, load_config, normalize_max_duration
from src.core.search_cache import get as cache_get
from src.core.search_cache import make_key as cache_key
from src.core.search_cache import put as cache_put
from src.providers import archive, bilibili, dailymotion, odysee, pexels, peertube, pixabay, wikimedia, youtube
from src.providers.base import ProviderError, VideoItem
from src.providers.resolve import looks_like_url, resolve_share_url

Job = Callable[[], tuple[list[VideoItem], bool]]
CHANNEL_SOURCE = "channels"
SOURCE_TIMEOUT = 12.0
BILIBILI_MAX_DURATION = bilibili.MAX_DURATION


def _keep(item: VideoItem, default_cap: int) -> bool:
    """推荐流时长过滤：默认上限读设置（0 = 不限），哔哩哔哩用自己的 10 分钟上限。"""
    seconds = int(item.duration or 0)
    if seconds <= 0:
        return False
    limit = BILIBILI_MAX_DURATION if item.source == "bilibili" else default_cap
    return limit <= 0 or seconds <= limit


def _safe(fn: Job) -> tuple[list[VideoItem], bool, str | None]:
    try:
        items, more = fn()
        return items, more, None
    except ProviderError as exc:
        return [], False, str(exc)
    except Exception as exc:
        return [], False, str(exc)


def search_videos(
    *,
    category_id: str,
    query: str,
    page: int,
    sources: list[str],
    per_page: int = 24,
) -> dict[str, Any]:
    cfg = load_config()
    purity = "nsfw" if str(cfg.get("purity") or "sfw") == "nsfw" else "sfw"
    duration_cap = normalize_max_duration(cfg.get("max_duration", DEFAULT_MAX_DURATION))
    cat = get_category(category_id) if category_id else None
    if cat and cat.get("adult") and purity != "nsfw":
        return {"items": [], "page": 1, "last_page": 1, "has_more": False, "errors": ["限制级分类需在设置中开启"]}
    keyword = query.strip()
    errors: list[str] = []
    collected: list[VideoItem] = []
    any_more = False
    cache_id = cache_key(
        {
            "c": category_id,
            "q": keyword,
            "p": page,
            "s": list(sources),
            "u": purity,
            "n": per_page,
            # 时长上限会影响过滤结果，必须进缓存键，否则改设置后仍读回旧页。
            "d": duration_cap,
        }
    )
    if not looks_like_url(keyword):
        cached = cache_get(cache_id)
        if cached:
            return cached

    if looks_like_url(keyword):
        item = resolve_share_url(keyword)
        if item:
            item.category = category_id or ""
            return {"items": [item.to_dict()], "page": 1, "last_page": 1, "has_more": False, "errors": []}
        return {"items": [], "page": 1, "last_page": 1, "has_more": False, "errors": ["无法识别该分享链接"]}

    jobs: list[tuple[str, Job]] = []
    text_q = category_query(cat, keyword, purity, page=1)
    page_q = category_query(cat, keyword, purity, page=page)
    yt_key = str(cfg.get("youtube_api_key") or "")
    pexels_key = str(cfg.get("pexels_api_key") or "")
    pixabay_key = str(cfg.get("pixabay_api_key") or "")
    active = [s for s in sources if s]
    channel_only = active == [CHANNEL_SOURCE]

    if channel_only:
        channels = list((cat or {}).get("youtube_channels") or [])
        if not channels:
            channels = list((get_category("all") or {}).get("youtube_channels") or [])
        if channels and not (cat and cat.get("adult")):
            jobs.append(("channels", lambda: youtube.feed(channels, page, per_page)))
        else:
            errors.append("这个分类没有可浏览的 YouTube 频道")
    elif "youtube" in active and yt_key:
        jobs.append(("youtube", lambda: youtube.search(text_q, page, per_page, yt_key, purity=purity)))

    # 哔哩哔哩：推荐流（无关键词的「推荐」分类）用首页 rcmd，分类/关键词走中文搜索。
    if not channel_only and "bilibili" in sources and not (cat and cat.get("adult")):
        if not keyword and category_id in ("", "all"):
            jobs.append(("bilibili", lambda: bilibili.feed(page, per_page)))
        else:
            bili_q = bilibili_query(category_id, keyword)
            if bili_q:
                jobs.append(("bilibili", lambda: bilibili.search(bili_q, page, per_page)))

    if not channel_only and "dailymotion" in sources:
        dm_sort = "trending" if (cat and cat.get("show_all") and not keyword) else "relevance"
        jobs.append(("dailymotion", lambda: dailymotion.search(page_q, page, per_page, purity=purity, sort=dm_sort)))

    if not channel_only and "peertube" in sources:
        jobs.append(("peertube", lambda: peertube.search(page_q, page, per_page, purity=purity)))

    if not channel_only and "archive" in sources:
        jobs.append(("archive", lambda: archive.search(page_q, page, per_page, purity=purity)))

    if not channel_only and "odysee" in sources:
        jobs.append(("odysee", lambda: odysee.search(page_q, page, per_page, purity=purity)))

    if not channel_only and "wikimedia" in sources:
        jobs.append(("wikimedia", lambda: wikimedia.search(page_q, page, per_page, purity=purity)))

    if not channel_only and "pexels" in sources and pexels_key:
        jobs.append(("pexels", lambda: pexels.search(page_q, page, per_page, pexels_key)))

    if not channel_only and "pixabay" in sources and pixabay_key:
        jobs.append(("pixabay", lambda: pixabay.search(page_q, page, per_page, pixabay_key)))

    if not jobs:
        return {
            "items": [],
            "page": page,
            "last_page": 1,
            "has_more": False,
            "errors": errors or ["未启用可浏览的视频源（哔哩哔哩 / YouTube / Dailymotion / PeerTube / Archive / Odysee）"],
        }

    timed_out = False
    pool = ThreadPoolExecutor(max_workers=6)
    try:
        futures = {pool.submit(_safe, job): name for name, job in jobs}
        seen: set[object] = set()

        def take(fut: Any) -> None:
            nonlocal any_more
            name = futures[fut]
            try:
                items, more, err = fut.result()
            except Exception as exc:
                errors.append(f"{name}: {exc}")
                return
            if err:
                errors.append(f"{name}: {err}")
                return
            if not channel_only:
                items = [item for item in items if _keep(item, duration_cap)]
            any_more = any_more or more
            collected.extend(items)

        try:
            for fut in as_completed(futures, timeout=SOURCE_TIMEOUT):
                seen.add(fut)
                take(fut)
        except TimeoutError:
            timed_out = True
        for fut, name in futures.items():
            if fut in seen:
                continue
            if fut.done():
                take(fut)
                continue
            errors.append(f"{name}: 响应超时，已跳过")
            timed_out = True
            fut.cancel()
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    seen: set[str] = set()
    buckets: dict[str, list[VideoItem]] = {}
    for item in collected:
        item.category = category_id or ""
        key = f"{item.source}:{item.id}"
        if key in seen:
            continue
        seen.add(key)
        buckets.setdefault(item.source, []).append(item)

    unique: list[VideoItem] = []
    if len(buckets) <= 1:
        unique = next(iter(buckets.values()), [])
    else:
        index = 0
        while True:
            added = False
            for src in sources:
                rows = buckets.get(src) or []
                if index < len(rows):
                    unique.append(rows[index])
                    added = True
            if not added:
                break
            index += 1

    unique.sort(key=lambda item: 0 if item.media_url else 1)
    last_page = page + 1 if any_more else page
    result = {
        "items": [i.to_dict() for i in unique],
        "page": page,
        "last_page": last_page,
        "has_more": any_more,
        "errors": list(dict.fromkeys(errors)),
        "browse_sources": list(BROWSE_SOURCES),
        "youtube_mode": "search" if yt_key else "channel",
        "source_names": list(buckets.keys()),
    }
    if not errors and not timed_out:
        cache_put(cache_id, result)
    return result
