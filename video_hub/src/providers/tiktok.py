"""TikTok：官方 oEmbed + 官方嵌入播放。搜索需开放平台权限，此处支持分享链接导入。"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from src.providers.base import VideoItem, http_get

ID_RE = re.compile(r"/video/(\d+)")
SHORT_HOSTS = {"vm.tiktok.com", "vt.tiktok.com", "www.tiktok.com", "tiktok.com"}


def parse_video_id(url: str) -> str:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if "tiktok.com" not in host:
        return ""
    match = ID_RE.search(parsed.path)
    return match.group(1) if match else ""


def _expand(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host in {"vm.tiktok.com", "vt.tiktok.com"} or (host.endswith("tiktok.com") and "/t/" in parsed.path):
        try:
            resp = http_get(url, source="tiktok", timeout=12.0)
            return str(resp.url)
        except Exception:
            return url
    return url


def from_url(url: str) -> VideoItem | None:
    raw = url.strip()
    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    if "tiktok.com" not in host:
        return None
    final = _expand(raw)
    video_id = parse_video_id(final) or parse_video_id(raw)
    title = "TikTok 视频"
    author = ""
    thumb = ""
    try:
        resp = http_get(
            "https://www.tiktok.com/oembed",
            params={"url": final},
            source="tiktok",
            timeout=12.0,
        )
        if resp.status_code < 400:
            data = resp.json()
            title = str(data.get("title") or title)
            author = str(data.get("author_name") or "")
            thumb = str(data.get("thumbnail_url") or "")
    except Exception:
        pass
    if not video_id and not title:
        return None
    return VideoItem(
        id=video_id or final,
        source="tiktok",
        title=title,
        author=author,
        thumb=thumb,
        page_url=final,
        embed_url=f"https://www.tiktok.com/embed/v2/{video_id}" if video_id else "",
        region="foreign",
        hint="" if video_id else "已识别链接，可在原站打开",
    )


def search(query: str, page: int, per_page: int) -> tuple[list[VideoItem], int]:
    item = from_url(query)
    if item:
        return [item], 1
    return [], 1
