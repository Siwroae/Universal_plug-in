"""YouTube：公开 RSS / 上传列表 + 官方 Data API 搜索 + oEmbed。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import parse_qs, urlparse

from src.providers.base import ProviderError, VideoItem, http_error, http_get

ATOM = {"yt": "http://www.youtube.com/xml/schemas/2015", "a": "http://www.w3.org/2005/Atom"}
YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
CHANNEL_WINDOW = 4
_SEARCH_TOKENS: dict[tuple[str, str, int], str] = {}


def parse_video_id(url: str) -> str:
    text = url.strip()
    if YOUTUBE_ID_RE.match(text):
        return text
    parsed = urlparse(text)
    host = (parsed.hostname or "").lower()
    if host.endswith("youtu.be"):
        vid = parsed.path.strip("/").split("/")[0]
        return vid if YOUTUBE_ID_RE.match(vid) else ""
    if "youtube.com" in host:
        qs = parse_qs(parsed.query)
        if qs.get("v"):
            vid = qs["v"][0]
            return vid if YOUTUBE_ID_RE.match(vid) else ""
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live", "v"}:
            vid = parts[1]
            return vid if YOUTUBE_ID_RE.match(vid) else ""
    return ""


def embed_url(video_id: str) -> str:
    return f"https://www.youtube-nocookie.com/embed/{video_id}?rel=0&modestbranding=1&autoplay=1"


def page_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def thumb_url(video_id: str) -> str:
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"


def _item(video_id: str, title: str, author: str = "", duration: int = 0, hint: str = "") -> VideoItem:
    return VideoItem(
        id=video_id,
        source="youtube",
        title=title or video_id,
        author=author,
        thumb=thumb_url(video_id),
        page_url=page_url(video_id),
        embed_url=embed_url(video_id),
        duration=duration,
        region="foreign",
        hint=hint,
    )


def from_url(url: str) -> VideoItem | None:
    video_id = parse_video_id(url)
    if not video_id:
        return None
    try:
        resp = http_get(
            "https://www.youtube.com/oembed",
            params={"url": page_url(video_id), "format": "json"},
            source="youtube",
            timeout=12.0,
        )
        if resp.status_code < 400:
            data = resp.json()
            return _item(video_id, str(data.get("title") or video_id), str(data.get("author_name") or ""))
    except Exception:
        pass
    return _item(video_id, video_id)


def _parse_feed(xml_text: str) -> list[VideoItem]:
    root = ET.fromstring(xml_text)
    items: list[VideoItem] = []
    for entry in root.findall("a:entry", ATOM):
        vid = (entry.findtext("yt:videoId", default="", namespaces=ATOM) or "").strip()
        title = (entry.findtext("a:title", default="", namespaces=ATOM) or "").strip()
        author = ""
        author_el = entry.find("a:author", ATOM)
        if author_el is not None:
            author = (author_el.findtext("a:name", default="", namespaces=ATOM) or "").strip()
        if vid:
            items.append(_item(vid, title, author, hint="频道更新，不是短视频"))
    return items


def _uploads_playlist(channel_id: str) -> str:
    if channel_id.startswith("UC") and len(channel_id) > 2:
        return "UU" + channel_id[2:]
    return ""


def _fetch_atom(params: dict[str, str]) -> list[VideoItem]:
    resp = http_get(
        "https://www.youtube.com/feeds/videos.xml",
        params=params,
        source="youtube",
        timeout=8.0,
    )
    if resp.status_code >= 400:
        raise ProviderError(f"YouTube RSS {resp.status_code}")
    if "<feed" not in resp.text:
        raise ProviderError("YouTube RSS 无内容")
    return _parse_feed(resp.text)


def _channel_items(cid: str) -> tuple[list[VideoItem], Exception | None]:
    attempts = [{"channel_id": cid}]
    playlist = _uploads_playlist(cid)
    if playlist:
        attempts.append({"playlist_id": playlist})
    last_err: Exception | None = None
    for params in attempts:
        try:
            got = _fetch_atom(params)
            if got:
                return got, None
        except Exception as exc:
            last_err = exc
            continue
    return [], last_err


def feed(channel_ids: list[str], page: int = 1, per_page: int = 12) -> tuple[list[VideoItem], bool]:
    ids = [c for c in channel_ids if c]
    start = (max(1, page) - 1) * CHANNEL_WINDOW
    window = ids[start : start + CHANNEL_WINDOW]
    has_more = start + CHANNEL_WINDOW < len(ids)
    if not window:
        return [], False
    collected: list[VideoItem] = []
    last_err: Exception | None = None
    seen: set[str] = set()
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(_channel_items, cid): cid for cid in window}
        for fut in as_completed(futures):
            got, err = fut.result()
            if err:
                last_err = err
            for item in got:
                if item.id in seen:
                    continue
                seen.add(item.id)
                collected.append(item)
    if not collected and last_err:
        raise http_error("YouTube", last_err)
    if per_page and len(collected) > per_page:
        collected = collected[:per_page]
    return collected, has_more


def _iso_seconds(value: str) -> int:
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value or "")
    if not match:
        return 0
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def _fill_durations(items: list[VideoItem], api_key: str) -> None:
    ids = [item.id for item in items if item.id]
    if not ids or not api_key:
        return
    resp = http_get(
        "https://www.googleapis.com/youtube/v3/videos",
        params={"part": "contentDetails", "id": ",".join(ids[:50]), "key": api_key},
        source="youtube",
        timeout=8.0,
    )
    if resp.status_code == 403:
        raise ProviderError("YouTube API Key 无效或配额不足")
    resp.raise_for_status()
    found: dict[str, int] = {}
    for row in resp.json().get("items") or []:
        vid = str(row.get("id") or "")
        raw = str((row.get("contentDetails") or {}).get("duration") or "")
        if vid:
            found[vid] = _iso_seconds(raw)
    for item in items:
        item.duration = found.get(item.id, 0)


def search(
    query: str,
    page: int,
    per_page: int,
    api_key: str,
    page_token: str = "",
    *,
    purity: str = "sfw",
) -> tuple[list[VideoItem], bool]:
    if not api_key:
        raise ProviderError("YouTube 关键词搜索需要 Data API Key")
    cache_key = (query, purity, page)
    token = page_token or (_SEARCH_TOKENS.get(cache_key) if page > 1 else "")
    params: dict[str, Any] = {
        "part": "snippet",
        "q": query,
        "type": "video",
        "videoDuration": "short",
        "maxResults": min(per_page, 24),
        "key": api_key,
        "safeSearch": "none" if purity == "nsfw" else "strict",
    }
    if token:
        params["pageToken"] = token
    try:
        resp = http_get(
            "https://www.googleapis.com/youtube/v3/search",
            params=params,
            source="youtube",
            timeout=16.0,
        )
        if resp.status_code == 403:
            raise ProviderError("YouTube API Key 无效或配额不足")
        resp.raise_for_status()
        payload = resp.json()
    except ProviderError:
        raise
    except Exception as exc:
        raise http_error("YouTube", exc) from exc

    items: list[VideoItem] = []
    for row in payload.get("items") or []:
        vid = ((row.get("id") or {}).get("videoId") or "").strip()
        snippet = row.get("snippet") or {}
        if not vid:
            continue
        items.append(_item(vid, str(snippet.get("title") or vid), str(snippet.get("channelTitle") or "")))
    next_token = str(payload.get("nextPageToken") or "")
    if next_token:
        _SEARCH_TOKENS[(query, purity, page + 1)] = next_token
    _fill_durations(items, api_key)
    items = [item for item in items if 0 < item.duration <= 60]
    return items, bool(next_token)
