"""哔哩哔哩：免 Key 推荐流 / 关键词搜索 / 分享链接解析（国内直连）。"""

from __future__ import annotations

import html
import re
import threading
import time
from typing import Any
from urllib.parse import urlparse

from src.providers.base import ProviderError, VideoItem, http_get

API = "https://api.bilibili.com"
REFERER = "https://www.bilibili.com/"
PLAYER = "https://player.bilibili.com/player.html"
TAB_FEED = f"{API}/x/web-interface/index/top/feed/rcmd"
TAB_SEARCH = f"{API}/x/web-interface/search/type"
SPI = f"{API}/x/frontend/finger/spi"
VIEW = f"{API}/x/web-interface/view"

# B 站推荐/搜索默认给整片，10 分钟是自家上限，避免被默认 60 秒短片阈值整片滤掉。
MAX_DURATION = 600
COOKIE_TTL = 6 * 3600
SEARCH_DURATION = 1  # 搜索接口的「10 分钟以内」筛选

BVID_RE = re.compile(r"(BV[0-9A-Za-z]{10})")
BARE_ID_RE = re.compile(r"^(?:BV[0-9A-Za-z]{10}|av\d+)$", re.I)
AID_RE = re.compile(r"(?:/video/av|\bav)(\d+)", re.I)
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")

_cookie_lock = threading.Lock()
_cookie_cache: dict[str, str] = {}
_cookie_expire = 0.0


def _https(url: str) -> str:
    """B 站图片常用 //i0.hdslb.com/... 或 http://，统一补成 https。"""
    value = (url or "").strip()
    if value.startswith("//"):
        return "https:" + value
    if value.startswith("http://"):
        return "https://" + value[len("http://") :]
    return value


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _clean_title(raw: str) -> str:
    text = html.unescape(TAG_RE.sub("", str(raw or "")))
    return SPACE_RE.sub(" ", text).strip()


def _duration_seconds(raw: Any) -> int:
    """'9:36' / '1:02:03' / 576 -> 秒。"""
    if isinstance(raw, (int, float)):
        return max(0, int(raw))
    text = str(raw or "").strip()
    if not text:
        return 0
    if text.isdigit():
        return int(text)
    parts = text.split(":")
    if len(parts) > 3:
        return 0
    seconds = 0
    for part in parts:
        if not part.strip().isdigit():
            return 0
        seconds = seconds * 60 + int(part.strip())
    return seconds


def _views_label(views: int) -> str:
    if views >= 100_000_000:
        return f"{views / 100_000_000:.1f}亿播放"
    if views >= 10_000:
        return f"{views / 10_000:.1f}万播放"
    return f"{views}播放"


def _embed_url(bvid: str = "", aid: str = "") -> str:
    if bvid:
        return f"{PLAYER}?bvid={bvid}&autoplay=0&high_quality=0"
    if aid:
        return f"{PLAYER}?aid={aid}&autoplay=0&high_quality=0"
    return ""


def _page_url(bvid: str = "", aid: str = "") -> str:
    if bvid:
        return f"https://www.bilibili.com/video/{bvid}"
    if aid:
        return f"https://www.bilibili.com/video/av{aid}"
    return "https://www.bilibili.com/"


def _item(
    bvid: str,
    title: str,
    author: str = "",
    thumb: str = "",
    page_url: str = "",
    duration: int = 0,
    *,
    aid: str = "",
    tags: list[str] | None = None,
    hint: str = "哔哩哔哩",
) -> VideoItem:
    return VideoItem(
        id=bvid or f"av{aid}",
        source="bilibili",
        title=title or bvid or f"av{aid}",
        author=author,
        thumb=_https(thumb),
        page_url=page_url or _page_url(bvid, aid),
        embed_url=_embed_url(bvid, aid),
        media_url="",
        duration=max(0, int(duration or 0)),
        tags=list(tags or []),
        category="",
        region="domestic",
        hint=hint,
    )


def _code_error(payload: dict[str, Any]) -> ProviderError:
    code = payload.get("code")
    message = str(payload.get("message") or "").strip()
    if code in (-352, -412, -401, -799):
        return ProviderError("哔哩哔哩触发风控，请稍后重试（国内网络直连即可）")
    if message:
        return ProviderError(f"哔哩哔哩接口失败 {code}: {message}")
    return ProviderError(f"哔哩哔哩接口失败 {code}")


def _bootstrap_cookies(force: bool = False) -> dict[str, str]:
    """取 buvid3/buvid4 指纹 cookie 并按 6 小时缓存（进程内）。"""
    global _cookie_expire
    now = time.time()
    with _cookie_lock:
        if not force and _cookie_cache and now < _cookie_expire:
            return dict(_cookie_cache)
    cookies: dict[str, str] = {}
    try:
        resp = http_get(SPI, headers={"Referer": REFERER}, source="bilibili", timeout=10.0)
        if resp.status_code < 400:
            data = (resp.json() or {}).get("data") or {}
            if data.get("b_3"):
                cookies["buvid3"] = str(data["b_3"])
            if data.get("b_4"):
                cookies["buvid4"] = str(data["b_4"])
    except Exception:
        # 指纹接口偶发失败时仍可用匿名请求，不让整个源直接挂掉。
        return dict(_cookie_cache)
    with _cookie_lock:
        if cookies:
            _cookie_cache.clear()
            _cookie_cache.update(cookies)
            _cookie_expire = now + COOKIE_TTL
        return dict(_cookie_cache)


def _request(url: str, params: dict[str, Any], timeout: float = 14.0) -> dict[str, Any]:
    try:
        resp = http_get(
            url,
            params=params,
            headers={"Referer": REFERER},
            cookies=_bootstrap_cookies(),
            source="bilibili",
            timeout=timeout,
        )
        resp.raise_for_status()
        payload = resp.json()
    except ProviderError:
        raise
    except Exception as exc:
        # B 站是国内直连源，别复用「国外源需要代理」那套提示。
        name = type(exc).__name__
        if "Timeout" in name or "Connect" in name:
            raise ProviderError("哔哩哔哩连接失败，请检查网络（B 站国内直连，不需要代理）") from exc
        raise ProviderError(f"哔哩哔哩请求失败：{name} {exc}") from exc
    if not isinstance(payload, dict):
        raise ProviderError("哔哩哔哩接口返回格式异常")
    if payload.get("code") not in (0, None):
        raise _code_error(payload)
    return payload


def _short(items: list[VideoItem]) -> list[VideoItem]:
    return [item for item in items if 0 < item.duration <= MAX_DURATION]


def feed(page: int = 1, per_page: int = 12) -> tuple[list[VideoItem], bool]:
    """首页推荐流（关键词为空时用）。"""
    page = max(1, int(page or 1))
    ps = min(max(int(per_page or 12), 1), 30)
    payload = _request(TAB_FEED, {"ps": ps, "fresh_idx": page, "fresh_type": 4})
    rows = (payload.get("data") or {}).get("item") or []
    items: list[VideoItem] = []
    for row in rows:
        if str(row.get("goto") or "") != "av":
            continue
        bvid = str(row.get("bvid") or "").strip()
        if not bvid:
            continue
        views = _int((row.get("stat") or {}).get("view"))
        title = _clean_title(str(row.get("title") or bvid))
        owner = str((row.get("owner") or {}).get("name") or "哔哩哔哩")
        uri = _https(str(row.get("uri") or "")) or _page_url(bvid)
        items.append(
            _item(
                bvid,
                title,
                owner,
                str(row.get("pic") or ""),
                uri,
                _int(row.get("duration")),
                tags=[_views_label(views)] if views > 0 else [],
            )
        )
    return _short(items), bool(rows)


def search(query: str, page: int = 1, per_page: int = 12) -> tuple[list[VideoItem], bool]:
    """关键词搜索；关键词为空时退回推荐流。"""
    keyword = (query or "").strip()
    if not keyword:
        return feed(page, per_page)
    page = max(1, int(page or 1))
    ps = min(max(int(per_page or 12), 1), 30)
    payload = _request(
        TAB_SEARCH,
        {
            "search_type": "video",
            "keyword": keyword,
            "page": page,
            "page_size": ps,
            "duration": SEARCH_DURATION,
        },
    )
    data = payload.get("data") or {}
    rows = data.get("result") or []
    items: list[VideoItem] = []
    for row in rows:
        bvid = str(row.get("bvid") or "").strip()
        if not bvid:
            continue
        arcurl = _https(str(row.get("arcurl") or ""))
        tags = [tag.strip() for tag in str(row.get("tag") or "").split(",") if tag.strip()]
        items.append(
            _item(
                bvid,
                _clean_title(str(row.get("title") or bvid)),
                str(row.get("author") or "哔哩哔哩"),
                str(row.get("pic") or ""),
                arcurl,
                _duration_seconds(row.get("duration")),
                tags=tags,
            )
        )
    items = _short(items)
    num_pages = _int(data.get("numPages"))
    has_more = page < num_pages if num_pages else bool(rows)
    return items, has_more


def looks_like_id(text: str) -> bool:
    return bool(BARE_ID_RE.match((text or "").strip()))


def parse_video_ref(text: str) -> tuple[str, str]:
    """从链接或裸号里取 (bvid, aid)，取不到的留空串。"""
    value = (text or "").strip()
    if not value:
        return "", ""
    bvid = BVID_RE.search(value)
    if bvid:
        return bvid.group(1), ""
    aid = AID_RE.search(value)
    if aid:
        return "", aid.group(1)
    return "", ""


def _expand_short(url: str) -> str:
    """b23.tv 短链跟随跳转拿到真实视频页。"""
    try:
        resp = http_get(url, headers={"Referer": REFERER}, source="bilibili", timeout=12.0)
        return str(resp.url or url)
    except Exception:
        return url


def _view_info(bvid: str = "", aid: str = "") -> dict[str, Any]:
    params: dict[str, Any] = {"bvid": bvid} if bvid else {"aid": aid}
    try:
        payload = _request(VIEW, params)
    except Exception:
        return {}
    data = payload.get("data") or {}
    return data if isinstance(data, dict) else {}


def from_url(url: str) -> VideoItem | None:
    """分享链接 / 裸 BV·av 号 -> 可播放 VideoItem（播放走官方 player 嵌入）。"""
    raw = (url or "").strip()
    if not raw:
        return None
    if looks_like_id(raw):
        bvid, aid = parse_video_ref(raw)
        return _from_ref(bvid, aid)
    host = (urlparse(raw).hostname or "").lower()
    if "b23.tv" in host:
        raw = _expand_short(raw)
        host = (urlparse(raw).hostname or "").lower()
    if "bilibili.com" not in host and "b23.tv" not in host:
        return None
    bvid, aid = parse_video_ref(raw)
    if not bvid and not aid:
        return None
    return _from_ref(bvid, aid)


def _from_ref(bvid: str, aid: str) -> VideoItem | None:
    meta = _view_info(bvid, aid)
    if meta:
        bvid = str(meta.get("bvid") or bvid).strip()
        aid = str(meta.get("aid") or aid).strip() if not bvid else aid
        return _item(
            bvid,
            _clean_title(str(meta.get("title") or bvid or f"av{aid}")),
            str((meta.get("owner") or {}).get("name") or "哔哩哔哩"),
            str(meta.get("pic") or ""),
            _page_url(bvid, aid),
            _int(meta.get("duration")),
            aid=aid,
        )
    if not bvid and not aid:
        return None
    title = f"哔哩哔哩视频 {bvid}" if bvid else f"哔哩哔哩视频 av{aid}"
    return _item(bvid, title, "哔哩哔哩", "", _page_url(bvid, aid), 0, aid=aid, hint="哔哩哔哩")
