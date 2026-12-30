"""按源执行、缓存和过滤；桌面端并行请求单源，任一源完成即可展示。"""

from __future__ import annotations

import hashlib
import time
from concurrent.futures import ThreadPoolExecutor, wait
from threading import BoundedSemaphore
from urllib.parse import urlparse

from src.core import health, policy, search_cache
from src.core.categories import get_category, match_category, public_categories
from src.core.filter import keep_item, match_size, search_text, sort_matches, source_allowed
from src.core.size import resolve_size
from src.providers import artic, beauty, cleveland, met, openverse, sohu360, wallhaven

_providers = {
    "artic": artic, "cleveland": cleveland, "met": met, "openverse": openverse,
    "wallhaven": wallhaven, "360": sohu360, "beauty": beauty,
}
_slots = {name: BoundedSemaphore(2) for name in _providers}
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="wallpaper-source")


def _reason(exc: Exception) -> str:
    text = str(exc).lower()
    cause = exc.__cause__ or exc
    status = getattr(getattr(cause, "response", None), "status_code", None)
    if status == 429 or "429 too many requests" in text:
        return "请求限流，稍后自动恢复"
    if status in (401, 403):
        return f"图源拒绝访问（HTTP {status}）"
    if status:
        return f"接口错误（HTTP {status}）"
    if isinstance(exc, TimeoutError) or "timeout" in text or "timed out" in text or "超时" in text:
        return "响应超时"
    if isinstance(cause, (ValueError, TypeError, KeyError, AttributeError)) or "expecting value" in text:
        return "响应解析失败"
    return "连接或接口异常"


def _wallhaven_without_text(item) -> bool:
    """搜索接口不返回标题和标签，分类已经由 Wallhaven 检索式限定。"""
    if (item.title or "").strip() or item.tags:
        return False
    host = (urlparse(item.url or item.page_url or "").hostname or "").lower()
    return host.endswith("wallhaven.cc")


def _wallhaven_key() -> str:
    from src.core.config import load_config

    return str(load_config().get("wallhaven_api_key") or "")


def _search_source(source: str, cat: dict, keyword: str, page: int, purity: str, limit: int, api_key: str):
    """人物类默认走人物区；风景类仍使用各自的检索词，避免全部结果都是山水。"""
    text = keyword.strip()
    if source == "wallhaven":
        base = (cat.get("wallhaven_nsfw_queries") or cat.get("wallhaven_queries") or [""])[0] if purity == "nsfw" else (cat.get("wallhaven_queries") or [""])[0]
        query = f"{base} {text}".strip()
        if cat.get("show_all") and not text:
            query = "woman"
        cats = "001" if cat.get("show_all") else str(cat.get("wallhaven_categories") or "111")
        return wallhaven.search(query, page=page, purity=purity, categories=cats,
                                sorting="relevance" if query else "toplist", api_key=api_key)
    if source == "360":
        cid = "6" if cat.get("show_all") else str(cat.get("cid360") or "")
        if text:
            return sohu360.search(text, page=page, count=limit, cid=cid or "all")
        return sohu360.by_category(cid, page=page, count=limit) if cid else ([], page)
    if source == "beauty":
        query = text or ("" if cat.get("show_all") else (cat.get("wallhaven_queries") or ["girl"])[0])
        return beauty.search(query, page, limit, purity, api_key)
    return _providers[source].search(search_text(cat, keyword), page, limit)


def _page(source: str, cat: dict, keyword: str, page: int, size: str, purity: str, limit: int) -> dict:
    allow_nsfw = purity == "nsfw" or bool(cat.get("adult"))
    api_key = _wallhaven_key()
    key_mark = hashlib.sha256(api_key.encode()).hexdigest()[:12] if api_key else ""
    key = search_cache.make_key(["people-v7", source, cat["id"], keyword, page, size, purity, limit, key_mark])
    cached = search_cache.get(key)
    if cached and isinstance(cached.get("items"), list) and all(
            isinstance(row, dict) and row.get("source") == source and policy.approved(row, allow_nsfw=allow_nsfw)
            for row in cached["items"]):
        return cached
    pause = health.cooldown(source)
    if pause:
        raise RuntimeError(f"暂时停用，{pause} 秒后重试")
    # 上一个分类还在收尾时排队等它放开，不要立刻回成空页。
    if not _slots[source].acquire(timeout=8):
        raise RuntimeError("请求繁忙，请稍后重试")
    start = time.monotonic()
    try:
        rows, last = _search_source(source, cat, keyword, page, "nsfw" if allow_nsfw else purity, limit, api_key)
        spec = resolve_size(size or "any")
        hits, dropped, unknown = [], 0, 0
        for item in rows:
            if item.source != source or not policy.approved(item.to_dict(), allow_nsfw=allow_nsfw):
                continue
            # Wallhaven 搜索不带标题和标签，分类词已经由检索式限定。安全图同样要保留。
            require_match = not _wallhaven_without_text(item)
            if not keep_item(item, cat, keyword, require_match=require_match, allow_anime=bool(cat.get("anime")),
                             purity="nsfw" if allow_nsfw else "sfw"):
                continue
            if not match_size(item, int(spec["min_w"]), int(spec["min_h"]), spec["ratio"]):
                dropped += 1
                unknown += int(not item.width or not item.height)
                continue
            item.category = cat["id"]
            hits.append(item)
        ranked = sort_matches(hits, cat, keyword)
        result = {"items": [i.to_dict() for i in ranked], "last_page": last, "raw_count": len(rows),
                  "size_dropped": dropped, "size_unknown": unknown}
    except Exception as exc:
        reason = _reason(exc)
        health.record(source, "search", (time.monotonic() - start) * 1000, reason)
        raise RuntimeError(reason) from exc
    finally:
        _slots[source].release()
    health.record(source, "search", (time.monotonic() - start) * 1000)
    if result["items"]:
        search_cache.put(key, result)
    return result


def _scheduled(name: str, cat: dict, keyword: str) -> bool:
    """没有对应栏目的图源不要返回空页，否则会把一次失败缓存成「没有图片」。"""
    if name == "360" and not keyword.strip() and not cat.get("show_all") and not str(cat.get("cid360") or ""):
        return False
    # 成人分类已经直接检索 Wallhaven。美女人像只服务人物区，避免把人物图混进风景。
    if name == "beauty":
        if cat.get("adult") or cat.get("anime"):
            return False
        bits = str(cat.get("wallhaven_categories") or "")
        if not cat.get("show_all") and bits and not bits.endswith("1"):
            return False
    return True


def search_wallpapers(*, category_id: str, query: str, page: int, sources: list[str],
                      purity: str = "sfw", size: str = "any", per_page: int = 24) -> dict:
    result = {"items": [], "page": page, "last_page": 1, "errors": [], "raw_count": 0,
              "size_dropped": 0, "size_unknown": 0, "source_names": []}
    cat = get_category(category_id or "all")
    query = query.strip()
    # 搜索词如果本身就是分类名，按该分类查，不再和侧栏当前分类做交集。
    # 「海景」里搜「性感」时，旧逻辑会去搜 ocean + 性感，图源直接返回空页。
    if query:
        matched = match_category(query)
        if matched and not (matched.get("adult") and purity != "nsfw"):
            cat = matched
            query = ""
        elif matched and matched.get("adult"):
            # 安全模式不开放成人分类，但仍用该分类的检索词查找安全分级结果。
            cat = {**matched, "adult": False}
            query = ""
    if cat and cat.get("adult") and purity != "nsfw":
        result["errors"].append("当前版本不提供该分类或内容级别")
        return result
    if not cat or cat["id"] not in {c["id"] for c in public_categories()} or purity not in {"sfw", "nsfw"}:
        result["errors"].append("当前版本不提供该分类或内容级别")
        return result
    names = [name for name in policy.approved_sources(sources) if source_allowed(name, purity) and _scheduled(name, cat, query)]
    if not names:
        result["errors"].append("没有已启用的可用图源")
        return result
    jobs = {_pool.submit(_page, name, cat, query.strip(), page, size, purity, per_page): name for name in names}
    # 图源本身最长约 18 秒。提前在 11 秒放弃时，页面已经显示无图，成功结果却在之后才写入缓存，必须再点一次才看得到。
    done, pending = wait(jobs, timeout=22)
    for job in pending:
        job.cancel()
        result["errors"].append(f"{policy.SOURCES[jobs[job]]}：响应超时")
    seen = set()
    for job in done:
        name = jobs[job]
        try:
            part = job.result()
        except Exception as exc:
            result["errors"].append(f"{policy.SOURCES[name]}：{exc}")
            continue
        for key in ("raw_count", "size_dropped", "size_unknown"):
            result[key] += part[key]
        result["last_page"] = max(result["last_page"], part["last_page"])
        for row in part["items"]:
            ident = (row["source"], row["id"])
            if ident in seen or row["url"] in seen:
                continue
            seen.update((ident, row["url"]))
            try:
                policy.register(row, allow_nsfw=purity == "nsfw")
            except ValueError:
                continue
            result["items"].append(row)
        if part["items"]:
            result["source_names"].append(name)
    # 当前分类和关键词组合没有结果时，再按关键词本身查一次。
    if query.strip() and not result["items"] and category_id not in {"", "all"}:
        retry = search_wallpapers(
            category_id="all", query=query, page=page, sources=sources,
            purity=purity, size=size, per_page=per_page,
        )
        if retry["items"]:
            return retry
        result["errors"] = list(dict.fromkeys([*result["errors"], *retry["errors"]]))
    return result
