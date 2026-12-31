"""仅在应用运行期间轮换本机图片；手动设置与自动轮换共用上张记录。"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from src.core import library

_DEFAULTS = {
    "enabled": False,
    "minutes": 30,
    "start_hour": 0,
    "end_hour": 24,
    "favorites_only": False,
}
_cv = threading.Condition()
_worker: threading.Thread | None = None
_last_error = ""


def _state_path() -> Path:
    return library.library_path().with_name("rotation.json")


def _validate(minutes: int, start_hour: int, end_hour: int) -> None:
    if not 1 <= minutes <= 1440:
        raise ValueError("轮换间隔应为 1–1440 分钟")
    if not 0 <= start_hour <= 23 or not 0 <= end_hour <= 24:
        raise ValueError("开始小时应为 0–23，结束小时应为 0–24")


def _read() -> dict[str, Any]:
    state = {**_DEFAULTS, "current": "", "previous": ""}
    try:
        data = json.loads(_state_path().read_text(encoding="utf-8"))
        if isinstance(data, dict):
            for key, default in state.items():
                if type(data.get(key)) is type(default):
                    state[key] = data[key]
            _validate(state["minutes"], state["start_hour"], state["end_hour"])
    except (FileNotFoundError, ValueError):
        state.update(_DEFAULTS)
    return state


def get_settings() -> dict[str, Any]:
    with _cv:
        state = _read()
        return {
            **{key: state[key] for key in _DEFAULTS},
            "can_restore": Path(state["previous"]).is_file(),
            "last_error": _last_error,
        }


def configure(enabled: bool, minutes: int, start_hour: int, end_hour: int,
              favorites_only: bool) -> dict[str, Any]:
    global _last_error
    _validate(minutes, start_hour, end_hour)
    with _cv:
        state = _read()
        state.update(enabled=enabled, minutes=minutes, start_hour=start_hour,
                     end_hour=end_hour, favorites_only=favorites_only)
        library._atomic_json(_state_path(), state)
        _last_error = ""
        if enabled:
            from src.core import favorites
            active = favorites.active_rotation()
            if active:
                rotation = active["rotation"]
                favorites.configure_rotation(
                    active["id"], False, rotation["minutes"], rotation["start_hour"], rotation["end_hour"],
                )
        _cv.notify_all()
        return get_settings()


def _current_wallpaper() -> str:
    if sys.platform == "win32":
        buf = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.user32.SystemParametersInfoW(0x0073, len(buf), buf, 0):
            return buf.value
    return ""


# 路径只放在环境变量里，避免拼进命令后被当成代码执行。
_PS_SET = (
    "$path = $env:WALLPAPER_HUB_PATH; "
    "if (-not $path -or -not (Test-Path -LiteralPath $path)) { exit 2 }; "
    "Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; "
    "public class WallpaperHubSet { "
    "[DllImport(\"user32.dll\", EntryPoint=\"SystemParametersInfoW\", CharSet=CharSet.Unicode, SetLastError=true)] "
    "public static extern bool Set(int a, int b, string c, int d); }'; "
    "if (-not [WallpaperHubSet]::Set(20, 0, $path, 3)) { exit 3 }"
)


def _desktop_changed(path: str) -> bool:
    try:
        return bool(ctypes.windll.user32.SystemParametersInfoW(20, 0, path, 0x01 | 0x02))
    except Exception:
        return False


def _set_wallpaper_via_powershell(path: str) -> None:
    """未签名程序直接改壁纸会被系统拒绝，改由系统自带的 PowerShell 完成。"""
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not exe.is_file():
        raise ValueError("系统拒绝设置桌面壁纸")
    env = os.environ.copy()
    env["WALLPAPER_HUB_PATH"] = str(path)
    try:
        result = subprocess.run(
            [str(exe), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _PS_SET],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("系统拒绝设置桌面壁纸") from exc
    if result.returncode != 0:
        lines = [line.strip() for line in f"{result.stderr or ''}\n{result.stdout or ''}".splitlines() if line.strip()]
        detail = lines[-1] if lines else f"退出码 {result.returncode}"
        raise ValueError(f"系统拒绝设置桌面壁纸：{detail[:180]}")


def _set_wallpaper(path: str) -> None:
    if sys.platform != "win32":
        raise ValueError("设为桌面仅支持 Windows")
    if _desktop_changed(path):
        return
    _set_wallpaper_via_powershell(path)


def apply(path: str) -> None:
    """仅在系统设置成功后更新历史，首次切换也可恢复应用启动前的桌面。"""
    with _cv:
        target = Path(path).resolve()
        if not target.is_file():
            raise ValueError("壁纸文件不存在")
        library._image_info(target)
        state = _read()
        _switch(state, target, _current_wallpaper() or state["current"])


def _switch(state: dict[str, Any], target: Path, current: str) -> None:
    global _last_error
    _set_wallpaper(str(target))
    if current and Path(current) != target:
        state["previous"] = current
    state["current"] = str(target)
    library._atomic_json(_state_path(), state)
    _last_error = ""


def next_wallpaper() -> dict[str, Any]:
    """手动切换不受时段限制。启用了收藏分组轮换时，只在该分组内循环。"""
    from src.core import favorites

    group = favorites.active_rotation()
    if group:
        return _next_favorite(group["id"])
    with _cv:
        state = _read()
        rows = [row for row in library.load_library()
                if row.get("path") and (not state["favorites_only"] or row.get("favorite"))]
        current = _current_wallpaper() or state["current"]
        start = next((i + 1 for i, row in enumerate(rows) if Path(row["path"]) == Path(current)), 0)
        for row in rows[start:] + rows[:start]:
            path = Path(row["path"])
            try:
                if not path.is_file():
                    continue
                library._image_info(path)
            except (ValueError, OSError):
                continue
            _switch(state, path, current)
            return row
        raise ValueError("收藏中没有可用图片" if state["favorites_only"] else "图库中没有可用图片")


def _next_favorite(group_id: str) -> dict[str, Any]:
    from src.core import favorites

    with _cv:
        state = _read()
        rows = favorites.rotation_items(group_id)
        current = _current_wallpaper() or state["current"]
        start = 0
        for index, row in enumerate(rows):
            path = str(row.get("path") or "")
            if path and Path(path) == Path(current):
                start = index + 1
                break
        ordered = rows[start:] + rows[:start]
        last_error = "这个分组里没有可用壁纸"
        for row in ordered:
            try:
                local = favorites.ensure_local(row)
                path = Path(str(local.get("path") or ""))
                if not path.is_file():
                    continue
                library._image_info(path)
            except (ValueError, OSError) as exc:
                last_error = str(exc)
                continue
            _switch(state, path, current)
            return local
        raise ValueError(last_error)


def restore() -> dict[str, str]:
    with _cv:
        previous = _read()["previous"]
        if not previous or not Path(previous).is_file():
            raise ValueError("上张壁纸不存在或已被移除")
        apply(previous)
        return {"path": previous}


def _active(hour: int, start: int, end: int) -> bool:
    if start < end:
        return start <= hour < end
    # 跨午夜，例如 22–6；起止相同表示全天。
    return hour >= start or hour < end


def _run() -> None:
    global _last_error
    # 刚启用时先换一张，不能先空等一个完整间隔，否则收藏轮换看起来像没生效。
    apply_now = True
    with _cv:
        while True:
            try:
                state = _read()
                from src.core import favorites
                group = favorites.active_rotation()
                schedule = group["rotation"] if group else state
                if not schedule["enabled"]:
                    apply_now = True
                    _cv.wait()
                    continue
                if apply_now:
                    apply_now = False
                    if _active(time.localtime().tm_hour, schedule["start_hour"], schedule["end_hour"]):
                        next_wallpaper()
                # 修改配置立即唤醒并重置倒计时；到点但不在时段内时每分钟复查。
                if _cv.wait(schedule["minutes"] * 60):
                    apply_now = True
                    continue
                while not _active(time.localtime().tm_hour, schedule["start_hour"], schedule["end_hour"]):
                    if _cv.wait(60):
                        apply_now = True
                        break
                else:
                    next_wallpaper()
            except Exception as exc:
                _last_error = str(exc)
                _cv.wait(60)


def wake() -> None:
    with _cv:
        _cv.notify_all()


def start() -> None:
    global _worker
    with _cv:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, name="wallpaper-rotation", daemon=True)
            _worker.start()
