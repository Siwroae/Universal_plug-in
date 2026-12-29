"""视频源公共类型与 HTTP 客户端。"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urlparse

import httpx

from src.core.config import FOREIGN_SOURCES, load_config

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
    "youtube.com",
    "youtu.be",
    "ytimg.com",
    "ggpht.com",
    "googleusercontent.com",
    "tiktok.com",
    "tiktokcdn.com",
    "tiktokcdn-us.com",
    "instagram.com",
    "cdninstagram.com",
    "fbcdn.net",
    "douyin.com",
    "douyincdn.com",
    "iesdouyin.com",
    "byteimg.com",
    "ibytedtos.com",
    "kuaishou.com",
    "kuaishou.cn",
    "kwimgs.com",
    "yximgs.com",
    "dailymotion.com",
    "dmcdn.net",
    "pixabay.com",
    "pexels.com",
    "vimeo.com",
    "vimeocdn.com",
    "sepiasearch.org",
    "peertube.tv",
    "peertube.social",
    "framatube.org",
    "video.blender.org",
    "archive.org",
    "odysee.com",
    "odycdn.com",
    "lbry.com",
    "lbry.tv",
    "wikimedia.org",
    "wikipedia.org",
    "bilibili.com",
    "hdslb.com",
    "biliimg.com",
    "b23.tv",
)

ProxyMode = Literal["auto", "on", "off"]


@dataclass
class VideoItem:
    id: str
    source: str
    title: str
    author: str
    thumb: str
    page_url: str
    embed_url: str = ""
    media_url: str = ""
    duration: int = 0
    tags: list[str] = field(default_factory=list)
    category: str = ""
    region: str = ""
    hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": self.source,
            "title": self.title,
            "author": self.author,
            "thumb": self.thumb,
            "page_url": self.page_url,
            "embed_url": self.embed_url,
            "media_url": self.media_url,
            "duration": self.duration,
            "tags": self.tags,
            "category": self.category,
            "region": self.region,
            "hint": self.hint,
        }


class ProviderError(RuntimeError):
    pass


def configured_proxy() -> str | None:
    raw = str(load_config().get("http_proxy") or "").strip()
    if not raw:
        return None
    if "://" not in raw:
        raw = "http://" + raw
    parsed = urlparse(raw)
    if parsed.scheme not in PROXY_SCHEMES:
        return None
    return raw


def should_use_proxy(source: str = "", mode: ProxyMode = "auto") -> bool:
    if mode == "on":
        return bool(configured_proxy())
    if mode == "off":
        return False
    cfg = load_config()
    if not cfg.get("http_proxy"):
        return False
    if not cfg.get("proxy_foreign_only", True):
        return True
    return source in FOREIGN_SOURCES or not source


def _client_kwargs(
    timeout: float,
    headers: dict[str, str] | None,
    *,
    proxy: str | None | bool = True,
    cookies: dict[str, str] | None = None,
) -> dict[str, Any]:
    merged = dict(DEFAULT_HEADERS)
    if headers:
        merged.update(headers)
    if proxy is True:
        explicit = configured_proxy()
    elif proxy is False:
        explicit = None
    else:
        explicit = proxy
    kwargs: dict[str, Any] = {
        "timeout": httpx.Timeout(timeout, connect=10.0),
        "follow_redirects": True,
        "headers": merged,
        "trust_env": False,
    }
    if explicit:
        kwargs["proxy"] = explicit
    if cookies:
        kwargs["cookies"] = dict(cookies)
    return kwargs


def http_client(
    timeout: float = 18.0,
    headers: dict[str, str] | None = None,
    *,
    proxy: str | None | bool = True,
    cookies: dict[str, str] | None = None,
) -> httpx.Client:
    return httpx.Client(**_client_kwargs(timeout, headers, proxy=proxy, cookies=cookies))


def async_http_client(
    timeout: float = 45.0,
    headers: dict[str, str] | None = None,
    *,
    proxy: str | None | bool = True,
    cookies: dict[str, str] | None = None,
) -> httpx.AsyncClient:
    return httpx.AsyncClient(**_client_kwargs(timeout, headers, proxy=proxy, cookies=cookies))


def http_get(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    cookies: dict[str, str] | None = None,
    timeout: float = 18.0,
    source: str = "",
    proxy_mode: ProxyMode = "auto",
) -> httpx.Response:
    use_proxy = should_use_proxy(source, proxy_mode)
    proxies: list[str | None] = []
    if use_proxy:
        proxies.append(configured_proxy())
    proxies.append(None)
    last: Exception | None = None
    seen: set[str] = set()
    for proxy in proxies:
        key = proxy or ""
        if key in seen:
            continue
        seen.add(key)
        try:
            with http_client(timeout=timeout, headers=headers, proxy=proxy, cookies=cookies) as client:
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


def http_error(name: str, exc: Exception) -> ProviderError:
    text = str(exc)
    if "407" in text or "proxy" in text.lower():
        return ProviderError(f"{name} 代理不可用，请检查设置中的代理地址")
    if "403" in text:
        return ProviderError(f"{name} 被拦截，国外源请开启可用代理")
    if "404" in text:
        return ProviderError(f"{name} 接口不存在")
    if "ConnectError" in type(exc).__name__ or "timeout" in text.lower() or "Timeout" in type(exc).__name__:
        return ProviderError(f"{name} 连接失败，国外源需要可用代理")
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
    if any(host == suffix or host.endswith("." + suffix) for suffix in ALLOWED_HOST_SUFFIXES):
        return True
    # PeerTube 等实例域名不在固定名单里，公网封面同样放行。
    return True


def referer_for(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    mapping = (
        (("youtube.com", "youtu.be", "ytimg.com"), "https://www.youtube.com/"),
        (("tiktok.com", "tiktokcdn.com"), "https://www.tiktok.com/"),
        (("instagram.com", "cdninstagram.com", "fbcdn.net"), "https://www.instagram.com/"),
        (("douyin.com", "iesdouyin.com", "byteimg.com"), "https://www.douyin.com/"),
        (("kuaishou.com", "kwimgs.com", "yximgs.com"), "https://www.kuaishou.com/"),
        (("dailymotion.com", "dmcdn.net"), "https://www.dailymotion.com/"),
        (("pexels.com",), "https://www.pexels.com/"),
        (("pixabay.com",), "https://pixabay.com/"),
        (("vimeo.com", "vimeocdn.com"), "https://vimeo.com/"),
    )
    for suffixes, referer in mapping:
        if any(host == s or host.endswith("." + s) for s in suffixes):
            return referer
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.hostname}/"


_shared_async: httpx.AsyncClient | None = None
_shared_proxy: str | None = object()  # type: ignore[assignment]


def reset_shared_async_client() -> None:
    global _shared_async, _shared_proxy
    _shared_async = None
    _shared_proxy = object()  # type: ignore[assignment]


async def shared_async_client() -> httpx.AsyncClient:
    global _shared_async, _shared_proxy
    proxy = configured_proxy()
    if _shared_async is None or proxy != _shared_proxy:
        old = _shared_async
        _shared_async = async_http_client(timeout=45.0, proxy=proxy)
        _shared_proxy = proxy
        if old is not None:
            try:
                await old.aclose()
            except Exception:
                pass
    return _shared_async
