"""应用配置。"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

ALL_SOURCES = (
    "youtube",
    "bilibili",
    "dailymotion",
    "peertube",
    "archive",
    "odysee",
    "wikimedia",
    "pexels",
    "pixabay",
    "tiktok",
    "instagram",
    "douyin",
    "kuaishou",
)
FOREIGN_SOURCES = {
    "youtube",
    "tiktok",
    "instagram",
    "dailymotion",
    "peertube",
    "archive",
    "odysee",
    "wikimedia",
    "pexels",
    "pixabay",
}
DOMESTIC_SOURCES = {"bilibili", "douyin", "kuaishou"}
BROWSE_SOURCES = ("youtube", "bilibili", "dailymotion", "peertube", "archive", "odysee", "wikimedia", "pexels", "pixabay")
DEFAULT_MAX_DURATION = 60
MAX_DURATION_VALUES = (0, 60, 180, 600)
_PROXY_PREFIXES = ("http://", "https://", "socks5://", "socks5h://", "socks4://")


def app_dir() -> Path:
    root = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "VideoHub"
    root.mkdir(parents=True, exist_ok=True)
    return root


def default_library_hint() -> Path:
    videos = Path.home() / "Videos" / "VideoHub"
    videos.mkdir(parents=True, exist_ok=True)
    return videos


def config_path() -> Path:
    return app_dir() / "config.json"


def library_path() -> Path:
    return app_dir() / "favorites.json"


DEFAULTS: dict[str, Any] = {
    "sources": ["youtube", "bilibili", "dailymotion", "peertube", "archive", "odysee", "wikimedia"],
    "http_proxy": "",
    "proxy_foreign_only": True,
    "youtube_api_key": "",
    "instagram_access_token": "",
    "pexels_api_key": "",
    "pixabay_api_key": "",
    "region": "CN",
    "purity": "sfw",
    "max_duration": DEFAULT_MAX_DURATION,
}


def normalize_max_duration(raw: Any) -> int:
    """推荐流时长上限（秒）：60 / 180 / 600，0 表示不限；其余一律回落到 60。"""
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_MAX_DURATION
    return value if value in MAX_DURATION_VALUES else DEFAULT_MAX_DURATION


def _normalize_proxy(raw: str) -> str:
    value = (raw or "").strip()
    if not value:
        return ""
    if "://" not in value:
        value = "http://" + value
    if not value.lower().startswith(_PROXY_PREFIXES):
        return ""
    return value


def load_config() -> dict[str, Any]:
    path = config_path()
    data = dict(DEFAULTS)
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update(loaded)
        except Exception:
            pass
    sources = [s for s in (data.get("sources") or []) if s in ALL_SOURCES]
    migrated = bool(data.get("feed_v2"))
    if not migrated:
        if "peertube" not in sources:
            sources = list(sources) + ["peertube"]
        data["feed_v2"] = True
        data["sources"] = sources or list(DEFAULTS["sources"])
        try:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    if not data.get("feed_v3"):
        for name in ("archive", "odysee", "wikimedia"):
            if name not in sources:
                sources.append(name)
        data["feed_v3"] = True
        data["sources"] = sources or list(DEFAULTS["sources"])
        try:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    if not data.get("feed_v4"):
        if "bilibili" not in sources:
            sources.append("bilibili")
        data["feed_v4"] = True
        data["sources"] = sources or list(DEFAULTS["sources"])
        try:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    data["sources"] = sources or list(DEFAULTS["sources"])
    data["http_proxy"] = _normalize_proxy(str(data.get("http_proxy") or ""))
    data["proxy_foreign_only"] = bool(data.get("proxy_foreign_only", True))
    data["youtube_api_key"] = str(data.get("youtube_api_key") or "").strip()
    data["instagram_access_token"] = str(data.get("instagram_access_token") or "").strip()
    data["pexels_api_key"] = str(data.get("pexels_api_key") or "").strip()
    data["pixabay_api_key"] = str(data.get("pixabay_api_key") or "").strip()
    data["region"] = str(data.get("region") or "CN").strip().upper() or "CN"
    data["purity"] = "nsfw" if str(data.get("purity") or "sfw").lower() == "nsfw" else "sfw"
    data["max_duration"] = normalize_max_duration(data.get("max_duration", DEFAULTS["max_duration"]))
    return data


def save_config(updates: dict[str, Any]) -> dict[str, Any]:
    data = load_config()
    data.update({k: v for k, v in updates.items() if v is not None})
    if isinstance(data.get("sources"), str):
        data["sources"] = [s.strip() for s in data["sources"].split(",") if s.strip()]
    if "sources" in data:
        cleaned = [s for s in (data.get("sources") or []) if s in ALL_SOURCES]
        data["sources"] = cleaned or list(DEFAULTS["sources"])
    data["http_proxy"] = _normalize_proxy(str(data.get("http_proxy") or ""))
    data["youtube_api_key"] = str(data.get("youtube_api_key") or "").strip()
    data["instagram_access_token"] = str(data.get("instagram_access_token") or "").strip()
    data["pexels_api_key"] = str(data.get("pexels_api_key") or "").strip()
    data["pixabay_api_key"] = str(data.get("pixabay_api_key") or "").strip()
    data["purity"] = "nsfw" if str(data.get("purity") or "sfw").lower() == "nsfw" else "sfw"
    data["max_duration"] = normalize_max_duration(data.get("max_duration", DEFAULTS["max_duration"]))
    config_path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def detect_system_proxy() -> str:
    """读取 Windows 系统代理，便于设置页预填。"""
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
        )
        enable, _ = winreg.QueryValueEx(key, "ProxyEnable")
        if not int(enable or 0):
            return ""
        server, _ = winreg.QueryValueEx(key, "ProxyServer")
        raw = str(server or "").strip()
        if not raw:
            return ""
        if "=" in raw:
            for part in raw.split(";"):
                if part.lower().startswith("http="):
                    raw = part.split("=", 1)[1]
                    break
        return _normalize_proxy(raw)
    except Exception:
        return ""


def apply_proxy_env() -> None:
    """让桌面内嵌页（YouTube/TikTok iframe）尽量继承同一代理。"""
    proxy = load_config().get("http_proxy") or ""
    if proxy:
        os.environ["HTTP_PROXY"] = proxy
        os.environ["HTTPS_PROXY"] = proxy
        os.environ["ALL_PROXY"] = proxy
    else:
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
            os.environ.pop(key, None)
