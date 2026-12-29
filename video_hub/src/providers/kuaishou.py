"""快手：解析分享短链与作品页。"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from src.providers.base import VideoItem, http_get

ID_RE = re.compile(r"/(short-video|fw/photo|photo)/([A-Za-z0-9_-]+)")
PHOTO_RE = re.compile(r"photoId=([A-Za-z0-9_-]+)")


def parse_video_id(url: str) -> str:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if "kuaishou.com" not in host and "chenzhongtech.com" not in host:
        return ""
    match = ID_RE.search(parsed.path)
    if match:
        return match.group(2)
    match = PHOTO_RE.search(parsed.query)
    return match.group(1) if match else ""


def _expand(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("v.kuaishou") or "chenzhongtech.com" in host:
        try:
            resp = http_get(url, source="kuaishou", proxy_mode="off", timeout=12.0)
            return str(resp.url)
        except Exception:
            return url
    return url


def from_url(url: str) -> VideoItem | None:
    raw = url.strip()
    host = (urlparse(raw).hostname or "").lower()
    if "kuaishou.com" not in host and "chenzhongtech.com" not in host:
        return None
    final = _expand(raw)
    video_id = parse_video_id(final) or parse_video_id(raw)
    page = f"https://www.kuaishou.com/short-video/{video_id}" if video_id else final
    return VideoItem(
        id=video_id or final,
        source="kuaishou",
        title="快手视频" + (f" {video_id}" if video_id else ""),
        author="",
        thumb="",
        page_url=page,
        embed_url="",
        region="domestic",
        hint="快手未提供公开搜索，已解析分享链接，请在原站观看",
    )


def search(query: str, page: int, per_page: int) -> tuple[list[VideoItem], int]:
    item = from_url(query)
    if item:
        return [item], 1
    return [], 1
