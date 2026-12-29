"""识别分享链接并分发到对应平台适配器。"""

from __future__ import annotations

from urllib.parse import urlparse

from src.providers import bilibili, douyin, instagram, kuaishou, tiktok, youtube
from src.providers.base import VideoItem

_URL_HINTS = ("http://", "https://", "www.", "v.douyin", "v.kuaishou", "youtu.be", "b23.tv", "bilibili.com")


def looks_like_url(text: str) -> bool:
    value = text.strip()
    if not value:
        return False
    # 裸 B 站 BV / av 号也当链接解析（粘贴 av170001、BV1xx411c7mD 直接出片）。
    if bilibili.looks_like_id(value):
        return True
    if value.startswith(_URL_HINTS) or "://" in value:
        return True
    host = (urlparse("https://" + value).hostname or "").lower()
    return any(
        token in host
        for token in (
            "youtube.com",
            "youtu.be",
            "tiktok.com",
            "instagram.com",
            "douyin.com",
            "kuaishou.com",
            "bilibili.com",
            "b23.tv",
        )
    )


def resolve_share_url(text: str) -> VideoItem | None:
    raw = text.strip()
    if not looks_like_url(raw):
        return None
    if not raw.startswith(("http://", "https://")):
        # 裸 BV / av 号不能补协议头，直接交给 B 站适配器。
        if bilibili.looks_like_id(raw):
            return bilibili.from_url(raw)
        raw = "https://" + raw.lstrip("/")
    for fn in (
        youtube.from_url,
        bilibili.from_url,
        tiktok.from_url,
        instagram.from_url,
        douyin.from_url,
        kuaishou.from_url,
    ):
        item = fn(raw)
        if item:
            return item
    return None
