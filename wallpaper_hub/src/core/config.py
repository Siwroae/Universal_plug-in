"""应用配置。"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from src.core.filter import normalize_purity
from src.core.policy import approved_sources

_app_dir_cache: Path | None = None
_writable_download_dir: str | None = None


def _dir_candidates() -> list[Path]:
    primary = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "WallpaperHub"
    if getattr(sys, "frozen", False):
        beside = Path(sys.executable).resolve().parent / "WallpaperHubData"
    else:
        beside = Path(__file__).resolve().parents[2] / "WallpaperHubData"
    return [primary, beside, Path.cwd() / "WallpaperHubData"]


def _ensure_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _seed_from(primary: Path, dest: Path) -> None:
    for name in ("config.json", "library.json"):
        source = primary / name
        target = dest / name
        if source.is_file() and not target.exists():
            try:
                shutil.copyfile(source, target)
            except OSError:
                pass


def data_roots() -> list[Path]:
    """程序可能写过配置和图库的目录，删除旧下载文件时也要认这些位置。"""
    return _dir_candidates()


def app_dir() -> Path:
    """优先使用本机应用目录；该目录被安全软件拦截时改到可写位置。"""
    global _app_dir_cache
    if _app_dir_cache is not None:
        return _app_dir_cache
    candidates = _dir_candidates()
    primary = candidates[0]
    for path in candidates:
        if not _ensure_writable(path):
            continue
        if path != primary:
            _seed_from(primary, path)
        _app_dir_cache = path
        return path
    raise PermissionError("无法写入配置目录，请允许 Wallpaper Hub 修改本机应用数据")


def default_download_dir() -> Path:
    return Path.home() / "Pictures" / "WallpaperHub"


def _can_write_dir(path: Path) -> bool:
    """目录已存在时 mkdir 也会成功；必须真正写一个文件才能发现「拒绝访问」。"""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def resolve_download_dir(preferred: str) -> tuple[str, bool]:
    """返回可用的下载目录，以及是否改离了原先选中的位置。

    Windows 会拦截未签名程序往「图片」等受保护文件夹里新建文件，报「拒绝访问」。
    这时改存到本机应用数据目录，下载才能完成。
    """
    global _writable_download_dir
    chosen = str(preferred or "").strip()
    if (
        _writable_download_dir
        and chosen
        and os.path.normcase(_writable_download_dir) == os.path.normcase(chosen)
        and Path(_writable_download_dir).is_dir()
    ):
        return _writable_download_dir, False
    candidates: list[Path] = []
    if chosen:
        candidates.append(Path(chosen))
    candidates.append(app_dir() / "Downloads")
    # 应用数据目录本身被拦截时，改到程序旁边的数据目录。
    for base in _dir_candidates():
        candidates.append(base / "Downloads")
    seen: set[str] = set()
    resolved: str | None = None
    for folder in candidates:
        key = os.path.normcase(str(folder))
        if key in seen:
            continue
        seen.add(key)
        if _can_write_dir(folder):
            resolved = str(folder)
            break
    if resolved is None:
        raise PermissionError("无法写入下载目录，请在设置里换一个文件夹")
    _writable_download_dir = resolved
    changed = bool(chosen) and os.path.normcase(resolved) != os.path.normcase(chosen)
    return resolved, changed


def config_path() -> Path:
    return app_dir() / "config.json"


def library_path() -> Path:
    return app_dir() / "library.json"


DEFAULTS: dict[str, Any] = {
    "download_dir": str(default_download_dir()),
    "sources": ["wallhaven", "360", "beauty"],
    "purity": "sfw",
    "size": "any",
    "per_page": 24,
    "http_proxy": "",
    "wallhaven_api_key": "",
    "run_in_background": True,
}

_PROXY_PREFIXES = ("http://", "https://", "socks5://", "socks5h://", "socks4://")


def normalize_wallhaven_key(raw: str | None) -> str:
    value = "".join(str(raw or "").split())
    return value[:128]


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
    # 1.1.0 初次试用只启用了博物馆。用户要求人物内容后，升级一次到人像图源。
    if data.get("source_policy") != "trial-2":
        data["sources"] = list(DEFAULTS["sources"])
    data["sources"] = approved_sources(data.get("sources") or []) or list(DEFAULTS["sources"])
    data["purity"] = normalize_purity(str(data.get("purity") or "sfw"))
    data["http_proxy"] = _normalize_proxy(str(data.get("http_proxy") or ""))
    data["wallhaven_api_key"] = normalize_wallhaven_key(data.get("wallhaven_api_key"))
    data["run_in_background"] = bool(data.get("run_in_background", True))
    try:
        download_dir, moved = resolve_download_dir(str(data.get("download_dir") or ""))
    except PermissionError:
        return data
    data["download_dir"] = download_dir
    if moved:
        try:
            config_path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
    return data


def save_config(updates: dict[str, Any]) -> dict[str, Any]:
    data = load_config()
    data.update(updates)
    data["source_policy"] = "trial-2"
    data["sources"] = approved_sources(data.get("sources") or []) or list(DEFAULTS["sources"])
    data["purity"] = normalize_purity(str(data.get("purity") or "sfw"))
    data["http_proxy"] = _normalize_proxy(str(data.get("http_proxy") or ""))
    data["wallhaven_api_key"] = normalize_wallhaven_key(data.get("wallhaven_api_key"))
    global _writable_download_dir
    _writable_download_dir = None
    download_dir, _moved = resolve_download_dir(str(data.get("download_dir") or ""))
    data["download_dir"] = download_dir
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
