"""抖音：解析分享短链与视频页，播放走原站页面（开放平台检索需企业资质）。"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from src.providers.base import VideoItem, http_get

ID_RE = re.compile(r"/video/(\d+)")
MODAL_RE = re.compile(r"modal_id=(\d+)")


def parse_video_id(url: str) -> str:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if "douyin.com" not in host and "iesdouyin.com" not in host:
        return ""
    match = ID_RE.search(parsed.path) or MODAL_RE.search(parsed.query)
    return match.group(1) if match else ""


def _expand(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host in {"v.douyin.com", "www.iesdouyin.com"} or host.endswith("douyin.com"):
        try:
            resp = http_get(url, source="douyin", proxy_mode="off", timeout=12.0)
            return str(resp.url)
        except Exception:
            return url
    return url


def from_url(url: str) -> VideoItem | None:
    raw = url.strip()
    host = (urlparse(raw).hostname or "").lower()
    if "douyin.com" not in host and "iesdouyin.com" not in host:
        return None
    final = _expand(raw)
    video_id = parse_video_id(final) or parse_video_id(raw)
    page = f"https://www.douyin.com/video/{video_id}" if video_id else final
    return VideoItem(
        id=video_id or final,
        source="douyin",
        title="抖音视频" + (f" {video_id}" if video_id else ""),
        author="",
        thumb="",
        page_url=page,
        embed_url="",
        region="domestic",
        hint="抖音未提供公开搜索，已解析分享链接，请在原站观看",
    )


def search(query: str, page: int, per_page: int) -> tuple[list[VideoItem], int]:
    item = from_url(query)
    if item:
        return [item], 1
    return [], 1
