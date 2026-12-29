"""把分享文案里的公开链接解析成可下载的视频或图片。"""

from __future__ import annotations

import base64
import ipaddress
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

_URL_RE = re.compile(r"https?://[^\s<>\"'，。！？、]+", re.I)
_DOUYIN_ID = re.compile(r"(?:/video/|modal_id=)(\d+)")
_IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "gif", "heic", "image"}
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)


def extract_url(text: str) -> str:
    match = _URL_RE.search(text or "")
    if not match:
        return ""
    return match.group(0).rstrip(").,]")


def _reject_reason(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return "只接受 http 或 https 公开链接"
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost"} or host.endswith(".local"):
        return "不能解析本机地址"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return ""
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
        return "不能解析内网地址"
    return ""


def expand_url(url: str) -> str:
    request = Request(url, headers={"User-Agent": _UA})
    try:
        with urlopen(request, timeout=12) as resp:
            final = resp.geturl() or url
    except Exception:
        final = url
    parsed = urlparse(final)
    host = (parsed.hostname or "").lower()
    if "douyin.com" in host or "iesdouyin.com" in host:
        found = _DOUYIN_ID.search(final)
        if found:
            return f"https://www.douyin.com/video/{found.group(1)}"
    return final


_THUMB_MAX = 3 * 1024 * 1024


def fetch_thumbnail(url: str, page_url: str) -> str:
    """用站点自己的 Referer 拉封面（B 站等会拦截外站引用），返回 data URL；失败返回空串。"""
    if not url or _reject_reason(url):
        return ""
    parsed = urlparse(page_url)
    referer = f"{parsed.scheme}://{parsed.netloc}/" if parsed.netloc else ""
    headers = {"User-Agent": _UA, "Accept": "image/*,*/*;q=0.8"}
    if referer:
        headers["Referer"] = referer
    try:
        with urlopen(Request(url, headers=headers), timeout=12) as resp:
            ctype = (resp.headers.get_content_type() or "").lower()
            if not ctype.startswith("image/"):
                return ""
            data = resp.read(_THUMB_MAX + 1)
    except Exception:
        return ""
    if not data or len(data) > _THUMB_MAX:
        return ""
    return f"data:{ctype};base64," + base64.b64encode(data).decode("ascii")


def _friendly(exc: BaseException) -> str:
    msg = str(exc)
    low = msg.lower()
    if isinstance(exc, PermissionError) or "winerror 5" in low or "拒绝访问" in msg or "permission denied" in low:
        return "保存目录没有写入权限，请换个文件夹后再试。"
    if "unsupported url" in low:
        return "这个链接暂时不能解析。支持抖音、TikTok、B站、小红书、微博、Instagram、YouTube 等公开链接。"
    if "fresh cookies" in low or "cookies" in low:
        return "这个平台拒绝了未登录的解析。抖音经常这样，可以换 B站、TikTok、小红书或 YouTube 的公开链接。"
    if any(token in low for token in ("login", "private", "sign in")):
        return "这条内容不公开或需要登录，解析不到下载地址。"
    if "timed out" in low or "timeout" in low:
        return "解析超时，请检查网络后重试。"
    return "解析失败：" + msg[:180]


def _ydl_opts(download: bool, kind: str, folder: Path | None) -> dict:
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": kind != "images",
        "playlistend": 30,
        "socket_timeout": 20,
        "retries": 1,
        "extractor_retries": 1,
        "http_headers": {"User-Agent": _UA},
    }
    if download and folder is not None:
        folder.mkdir(parents=True, exist_ok=True)
        opts["paths"] = {"home": str(folder)}
        opts["outtmpl"] = "%(title).60s [%(id)s].%(ext)s"
        opts["restrictfilenames"] = False
        opts["windowsfilenames"] = True
        ffmpeg = _ffmpeg_exe()
        if ffmpeg:
            opts["ffmpeg_location"] = ffmpeg
        if kind == "audio":
            opts["format"] = "ba/b"
        elif kind == "images":
            opts["format"] = "best"
        else:
            # B 站、YouTube 等把画面和声音分成两路，需要 ffmpeg 合并成一个 mp4。
            opts["format"] = "bv*+ba/b"
            opts["merge_output_format"] = "mp4"
    return opts


def _ffmpeg_exe() -> str:
    """随程序打包的 ffmpeg，用来合并音视频；取不到时返回空串。"""
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return ""


def _formats(info: dict) -> list[dict]:
    return [item for item in (info.get("formats") or []) if isinstance(item, dict)]


def _has_video(info: dict) -> bool:
    for item in _formats(info):
        if (item.get("vcodec") or "none") != "none" and item.get("url"):
            return True
    ext = str(info.get("ext") or "").lower()
    return ext in {"mp4", "webm", "mkv", "flv", "mov"}


def _has_audio(info: dict) -> bool:
    for item in _formats(info):
        vcodec = item.get("vcodec") or "none"
        acodec = item.get("acodec") or "none"
        if vcodec == "none" and acodec != "none" and item.get("url"):
            return True
    return False


def _is_image(info: dict) -> bool:
    ext = str(info.get("ext") or "").lower()
    if ext in _IMAGE_EXT and not _has_video(info):
        return True
    formats = _formats(info)
    if not formats or _has_video(info):
        return False
    return all(str(item.get("ext") or "").lower() in _IMAGE_EXT for item in formats if item.get("url"))


def _entries(info: dict) -> list[dict]:
    if info.get("_type") == "playlist":
        return [item for item in (info.get("entries") or []) if isinstance(item, dict)]
    return [info]


def _summarize(info: dict, page_url: str) -> dict:
    entries = _entries(info)
    images = [item for item in entries if _is_image(item)]
    video = next((item for item in entries if _has_video(item)), None)
    subject = video or (images[0] if images else (entries[0] if entries else info))
    title = str(subject.get("title") or info.get("title") or "未命名")
    author = str(subject.get("uploader") or subject.get("channel") or info.get("uploader") or "")
    site = str(subject.get("extractor_key") or info.get("extractor_key") or "")
    thumb = str(subject.get("thumbnail") or info.get("thumbnail") or "")
    has_video = video is not None
    has_audio = any(_has_audio(item) for item in entries)
    if has_video:
        kind = "video"
    elif images:
        kind = "images"
    elif has_audio:
        kind = "audio"
    else:
        kind = "video"
    return {
        "ok": True,
        "title": title,
        "author": author,
        "site": site,
        "pageUrl": str(subject.get("webpage_url") or info.get("webpage_url") or page_url),
        "thumbnail": thumb,
        "kind": kind,
        "hasVideo": has_video,
        "hasAudio": has_audio,
        "imageCount": len(images) if images else (0 if has_video else 0),
        "duration": subject.get("duration") if isinstance(subject.get("duration"), (int, float)) else None,
    }


def parse_share(text: str) -> dict:
    url = extract_url(text)
    if not url:
        return {"ok": False, "error": "没有找到链接。把分享文案整段粘贴进来即可。"}
    reason = _reject_reason(url)
    if reason:
        return {"ok": False, "error": reason}
    page = expand_url(url)
    reason = _reject_reason(page)
    if reason:
        return {"ok": False, "error": reason}
    try:
        import yt_dlp
    except ImportError:
        return {"ok": False, "error": "缺少解析组件，请重新打包或安装 yt-dlp。"}
    try:
        with yt_dlp.YoutubeDL(_ydl_opts(False, "images", None)) as ydl:
            info = ydl.extract_info(page, download=False)
    except Exception as exc:
        return {"ok": False, "error": _friendly(exc)}
    if not isinstance(info, dict):
        return {"ok": False, "error": "没有解析到可下载的内容。"}
    summary = _summarize(info, page)
    summary["sourceUrl"] = page
    summary["thumbnailData"] = fetch_thumbnail(str(summary.get("thumbnail") or ""), page)
    return summary


def download_share(text: str, kind: str, folder: Path) -> dict:
    parsed = parse_share(text)
    if not parsed.get("ok"):
        return parsed
    use_kind = kind if kind in {"video", "audio", "images"} else str(parsed.get("kind") or "video")
    if use_kind == "video" and not parsed.get("hasVideo"):
        use_kind = "images" if parsed.get("imageCount") else ("audio" if parsed.get("hasAudio") else "video")
    page = str(parsed.get("sourceUrl") or parsed.get("pageUrl") or "")
    try:
        import yt_dlp
    except ImportError:
        return {"ok": False, "error": "缺少解析组件，请重新打包或安装 yt-dlp。"}
    before = {path.resolve() for path in folder.glob("*") if path.is_file()} if folder.exists() else set()
    try:
        with yt_dlp.YoutubeDL(_ydl_opts(True, use_kind, folder)) as ydl:
            ydl.download([page])
    except Exception as exc:
        return {"ok": False, "error": _friendly(exc)}
    saved = [
        str(path)
        for path in folder.glob("*")
        if path.is_file() and path.resolve() not in before
    ]
    if not saved:
        return {"ok": False, "error": "解析成功，但没有写入文件。"}
    return {"ok": True, "saved": saved, "folder": str(folder), "title": parsed.get("title") or ""}
