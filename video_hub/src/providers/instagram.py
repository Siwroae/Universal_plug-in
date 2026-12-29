"""Instagram：从分享链接解析短码，走官方 embed；oEmbed 需 Meta Token。"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from src.core.config import load_config
from src.providers.base import VideoItem, http_get

CODE_RE = re.compile(r"/(p|reel|reels|tv)/([A-Za-z0-9_-]+)")


def parse_shortcode(url: str) -> str:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if "instagram.com" not in host:
        return ""
    match = CODE_RE.search(parsed.path)
    return match.group(2) if match else ""


def from_url(url: str) -> VideoItem | None:
    raw = url.strip()
    code = parse_shortcode(raw)
    if not code and "instagram.com" not in (urlparse(raw).hostname or ""):
        return None
    page = f"https://www.instagram.com/reel/{code}/" if code else raw
    title = "Instagram Reel"
    author = ""
    thumb = ""
    token = str(load_config().get("instagram_access_token") or "")
    if token:
        try:
            resp = http_get(
                "https://graph.facebook.com/v19.0/instagram_oembed",
                params={"url": page, "access_token": token},
                source="instagram",
                timeout=12.0,
            )
            if resp.status_code < 400:
                data = resp.json()
                title = str(data.get("title") or title)
                author = str(data.get("author_name") or "")
                thumb = str(data.get("thumbnail_url") or "")
        except Exception:
            pass
    return VideoItem(
        id=code or raw,
        source="instagram",
        title=title,
        author=author,
        thumb=thumb,
        page_url=page,
        embed_url=f"https://www.instagram.com/reel/{code}/embed" if code else "",
        region="foreign",
    )


def search(query: str, page: int, per_page: int) -> tuple[list[VideoItem], int]:
    item = from_url(query)
    if item:
        return [item], 1
    return [], 1
