"""试用版准入：只消费已筛选的原始候选项，不信任旧缓存或前端传入的来源。"""

from collections import OrderedDict
from threading import Lock
from urllib.parse import urlparse

from src.providers.base import CC0_URL, host_allowed

SOURCES = {
    "wallhaven": "Wallhaven 人物",
    "360": "360 美女",
    "beauty": "美女人像",
    "artic": "芝加哥艺术博物馆",
    "cleveland": "克利夫兰艺术博物馆",
    "met": "大都会艺术博物馆",
    "openverse": "Openverse（CC0 标记）",
}
_cc0_sources = {"artic", "cleveland", "met", "openverse"}
_excluded = {"pexels", "unsplash", "reddit", "pixabay"}
_excluded_hosts = ("pexels.com", "unsplash.com", "reddit.com", "redd.it", "pixabay.com")
_lock = Lock()
_items: OrderedDict[str, dict] = OrderedDict()
_urls: OrderedDict[str, str] = OrderedDict()


def approved_sources(sources: list[str]) -> list[str]:
    return list(dict.fromkeys(s for s in sources if s in SOURCES))


def approved(item: dict, *, allow_nsfw: bool = False) -> bool:
    source = item.get("source")
    if (source not in SOURCES or not item.get("id")
            or (item.get("nsfw") and not allow_nsfw)
            or str(item.get("origin", "")).lower() in _excluded):
        return False
    if source in _cc0_sources and (item.get("license") != "CC0" or item.get("license_url") != CC0_URL):
        return False
    for key in ("url", "thumb", "page_url"):
        url = item.get(key)
        if not isinstance(url, str) or not host_allowed(url):
            return False
        host = (urlparse(url).hostname or "").rstrip(".")
        if any(host == domain or host.endswith("." + domain) for domain in _excluded_hosts):
            return False
    return True


def _key(source: object, ident: object) -> str:
    return f"{source}:{ident}"


def register(item: dict, *, allow_nsfw: bool = False) -> None:
    """仅为本次运行中通过许可和内容过滤的结果开放预览与下载。

    同一张图可能同时来自 wallhaven 与 beauty 两个图源（URL 相同、来源不同），
    因此按「图源:编号」分别登记，不能只用 URL 作键，否则后登记的会覆盖先登记的。
    """
    if not approved(item, allow_nsfw=allow_nsfw):
        raise ValueError("作品未通过准入")
    with _lock:
        key = _key(item["source"], item["id"])
        _items[key] = item.copy()
        _items.move_to_end(key)
        for url in (item["url"], item["thumb"]):
            _urls[url] = item["source"]
            _urls.move_to_end(url)
        while len(_items) > 5000:
            _items.popitem(last=False)
        while len(_urls) > 10000:
            _urls.popitem(last=False)


def resolve(candidate: dict) -> dict:
    key = _key(candidate.get("source"), candidate.get("id"))
    with _lock:
        item = _items.get(key)
    if not item or str(candidate.get("url") or "") != item["url"]:
        raise ValueError("图片来源未准入或结果已过期，请重新搜索")
    return item.copy()


def image_source(url: str) -> str | None:
    with _lock:
        return _urls.get(url)
