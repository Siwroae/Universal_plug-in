"""壁纸源公共类型与 HTTP 客户端。"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "*/*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

PROXY_SCHEMES = {"http", "https", "socks5", "socks5h", "socks4"}

ALLOWED_HOST_SUFFIXES = (
    "wallhaven.cc",
    "qhimg.com",
    "qhimgs1.com",
    "qhmsg.com",
    "apc.360.cn",
    "360buyimg.com",
    "bing.com",
    "bing.net",
    "wikimedia.org",
    "wikipedia.org",
    "nasa.gov",
    "safebooru.org",
    "konachan.com",
    "yande.re",
    "zerochan.net",
    "anime-pictures.net",
    "tbib.org",
    "xbooru.com",
    "redd.it",
    "reddit.com",
    "redditmedia.com",
    "redditstatic.com",
    "imgur.com",
    "staticflickr.com",
    "flickr.com",
    "rawpixel.com",
    "nappy.co",
    "stocksnap.io",
    "pexels.com",
    "pixabay.com",
    "unsplash.com",
    "wordpress.com",
    "wp.com",
    "creativecommons.org",
    "metmuseum.org",
    "clevelandart.org",
    "peapix.com",
    "picsum.photos",
    "fastly.picsum.photos",
    "artic.edu",
    "openverse.org",
    "image.so.com",
    "konachan.net",
)

# 说明：host_allowed() 目前只拦截私网 / 回环 / 非法 scheme（Openverse 等源的图片域名无法穷举，
# 收紧会误伤），本列表是「已知来源登记表」与未来收紧的依据；新增图源时请同步登记。


CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/"


@dataclass
class WallpaperItem:
    id: str
    source: str
    title: str
    thumb: str
    url: str
    page_url: str = ""
    width: int = 0
    height: int = 0
    tags: list[str] = field(default_factory=list)
    category: str = ""
    nsfw: bool = False
    author: str = ""
    license: str = ""
    license_url: str = ""
    attribution: str = ""
    origin: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": self.source,
            "title": self.title,
            "thumb": self.thumb,
            "url": self.url,
            "page_url": self.page_url,
            "width": self.width,
            "height": self.height,
            "tags": self.tags,
            "category": self.category,
            "nsfw": self.nsfw,
            "author": self.author,
            "license": self.license,
            "license_url": self.license_url,
            "attribution": self.attribution,
            "origin": self.origin or self.source,
        }


class ProviderError(RuntimeError):
    pass


APP_UA = "WallpaperHub/1.1.0"
WIKI_UA = APP_UA


def configured_proxy() -> str | None:
    raw = ""
    try:
        from src.core.config import load_config

        raw = str(load_config().get("http_proxy") or "").strip()
    except Exception:
        raw = ""
    if not raw:
        return None
    if "://" not in raw:
        raw = "http://" + raw
    parsed = urlparse(raw)
    if parsed.scheme not in PROXY_SCHEMES:
        return None
    return raw


def proxy_candidates() -> list[str | None]:
    """代理优先、直连兜底的候选列表；None 表示显式直连（trust_env=False 下不会读环境代理）。"""
    primary = configured_proxy()
    candidates: list[str | None] = []
    seen: set[str] = set()
    for candidate in ([primary] if primary else []) + [None]:
        key = candidate or ""
        if key in seen:
            continue
        seen.add(key)
        candidates.append(candidate)
    return candidates


def _client_kwargs(
    timeout: float,
    headers: dict[str, str] | None,
    *,
    proxy: str | None | bool = True,
    async_mode: bool = False,
    connect: float | None = None,
) -> dict[str, Any]:
    merged = dict(DEFAULT_HEADERS)
    if headers:
        merged.update(headers)
    if proxy is True:
        explicit = configured_proxy()
    else:
        explicit = proxy
    connect_s = 6.0 if connect is None else connect
    kwargs: dict[str, Any] = {
        "timeout": httpx.Timeout(timeout, connect=min(timeout, connect_s)),
        "follow_redirects": True,
        "headers": merged,
        "trust_env": False,
    }
    if explicit:
        kwargs["proxy"] = explicit
    return kwargs


def http_client(
    timeout: float = 18.0,
    headers: dict[str, str] | None = None,
    *,
    proxy: str | None | bool = True,
    connect: float | None = None,
) -> httpx.Client:
    return httpx.Client(**_client_kwargs(timeout, headers, proxy=proxy, async_mode=False, connect=connect))


def async_http_client(
    timeout: float = 45.0,
    headers: dict[str, str] | None = None,
    *,
    proxy: str | None | bool = True,
    connect: float | None = None,
) -> httpx.AsyncClient:
    merged = {"Accept": "image/*,*/*;q=0.8"}
    if headers:
        merged.update(headers)
    return httpx.AsyncClient(**_client_kwargs(timeout, merged, proxy=proxy, async_mode=True, connect=connect))


def http_get(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 18.0,
) -> httpx.Response:
    """按配置代理请求；连接失败或 5xx 时回退直连一次。未配置代理则只直连一次。"""
    last: Exception | None = None
    for proxy in proxy_candidates():
        try:
            with http_client(timeout=timeout, headers=headers, proxy=proxy) as client:
                resp = client.get(url, params=params)
                if resp.status_code >= 500:
                    last = httpx.HTTPStatusError("server error", request=resp.request, response=resp)
                    continue
                return resp
        except Exception as exc:
            last = exc
            continue
    if last:
        raise last
    raise ProviderError("请求失败")


_shared_async: httpx.AsyncClient | None = None
_shared_proxy: str | None = object()  # type: ignore[assignment]


def reset_shared_async_client() -> None:
    global _shared_async, _shared_proxy
    if _shared_async is not None:
        try:
            import asyncio

            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(_shared_async.aclose())
            else:
                loop.run_until_complete(_shared_async.aclose())
        except Exception:
            pass
    _shared_async = None
    _shared_proxy = object()  # type: ignore[assignment]


async def shared_async_client() -> httpx.AsyncClient:
    global _shared_async, _shared_proxy
    proxy = configured_proxy()
    if _shared_async is None or proxy != _shared_proxy:
        old = _shared_async
        _shared_async = async_http_client(timeout=45.0, proxy=proxy, connect=20)
        _shared_proxy = proxy
        if old is not None:
            try:
                await old.aclose()
            except Exception:
                pass
    return _shared_async


def http_error(name: str, exc: Exception) -> ProviderError:
    text = str(exc)
    if "403" in text:
        return ProviderError(f"{name} 被拦截，当前网络访问不了该站")
    if "404" in text:
        return ProviderError(f"{name} 接口不存在")
    if "502" in text or "503" in text or "504" in text:
        return ProviderError(f"{name} 暂时不可用，稍后再试")
    return ProviderError(f"{name} 请求失败")


def _blocked_host(host: str) -> bool:
    if not host or host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
        return True
    if host.endswith(".local") or host.endswith(".internal") or host.endswith(".lan"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return (not ip.is_global) or ip.is_loopback or ip.is_link_local or ip.is_private
    except ValueError:
        return False


def host_allowed(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").lower()
    if _blocked_host(host):
        return False
    return True


def referer_for(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host.endswith("wallhaven.cc"):
        return "https://wallhaven.cc/"
    if host.endswith("wikimedia.org") or host.endswith("wikipedia.org"):
        return "https://commons.wikimedia.org/"
    if host.endswith("redd.it") or host.endswith("reddit.com") or host.endswith("redditmedia.com"):
        return "https://www.reddit.com/"
    if host.endswith("imgur.com"):
        return "https://imgur.com/"
    if host.endswith("bing.com") or host.endswith("bing.net"):
        return "https://www.bing.com/"
    if host.endswith("unsplash.com"):
        return "https://unsplash.com/"
    if host.endswith("pexels.com"):
        return "https://www.pexels.com/"
    if host.endswith("artic.edu"):
        return "https://www.artic.edu/"
    if host.endswith("clevelandart.org"):
        return "https://www.clevelandart.org/"
    if host.endswith("peapix.com"):
        return "https://peapix.com/"
    if host.endswith("metmuseum.org"):
        return "https://www.metmuseum.org/"
    if host.endswith("picsum.photos"):
        return "https://picsum.photos/"
    if host.endswith("flickr.com") or host.endswith("staticflickr.com"):
        return "https://www.flickr.com/"
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.hostname}/"
