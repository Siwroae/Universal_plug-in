"""pywebview desktop window launcher."""

from __future__ import annotations

import logging
import socket
import sys
import threading
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

_on_closed: Callable[[], None] | None = None
_closed_once = threading.Event()

_CLR_CONFIG = """<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <runtime>
    <loadFromRemoteSources enabled="true"/>
  </runtime>
</configuration>
"""


def _ensure_clr_config() -> None:
    """非系统盘上的单文件会把 DLL 解压到盘内，.NET 默认拒绝加载。先写好 exe.config。"""
    if not getattr(sys, "frozen", False):
        return
    try:
        cfg = Path(str(Path(sys.executable).resolve()) + ".config")
        if cfg.exists():
            return
        cfg.write_text(_CLR_CONFIG, encoding="utf-8")
    except OSError:
        logger.warning("failed to write clr config", exc_info=True)


def _webview_storage() -> Path | None:
    """WebView2 在 AppData 下建配置会失败，窗口就只剩白底。放在程序目录旁。"""
    if getattr(sys, "frozen", False):
        candidates = [Path(sys.executable).resolve().parent / "webview-data"]
    else:
        candidates = [Path(__file__).resolve().parents[2] / ".webview"]
    try:
        from src.core.config import app_dir

        candidates.append(app_dir() / "webview")
    except Exception:
        pass
    for folder in candidates:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            probe = folder / ".write-probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return folder
        except OSError:
            continue
    return None


def find_free_port(start: int = 8790) -> int:
    for port in range(start, start + 100):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return start


def launch_webview(
    title: str,
    port: int,
    on_closed: Callable[[], None] | None = None,
) -> bool:
    global _on_closed
    _on_closed = on_closed
    _closed_once.clear()
    url = f"http://127.0.0.1:{port}"

    _ensure_clr_config()
    try:
        import webview
    except ImportError:
        logger.warning("pywebview not installed, opening browser")
        import webbrowser

        webbrowser.open(url)
        return False

    def _fire_closed() -> None:
        if _closed_once.is_set():
            return
        _closed_once.set()
        cb = _on_closed
        if cb is not None:
            try:
                cb()
            except Exception:
                logger.exception("on_closed callback failed")

    try:
        window = webview.create_window(
            title,
            url,
            width=1380,
            height=900,
            min_size=(1100, 720),
        )
        from src.core import background

        background.bind_window(window)

        def _on_closing():
            if background.should_hide_on_close():
                background.hide_window()
                return False
            return True

        try:
            window.events.closing += _on_closing
            window.events.closed += _fire_closed
        except Exception:
            pass
        background.start_tray()
        storage = _webview_storage()
        if storage:
            webview.start(private_mode=False, storage_path=str(storage))
        else:
            webview.start(private_mode=False)
        _fire_closed()
        return True
    except Exception as e:
        logger.warning("webview failed: %s, opening browser", e)
        import webbrowser

        webbrowser.open(url)
        return False


def open_folder_dialog(title: str = "选择保存目录") -> str | None:
    try:
        import webview

        if not webview.windows:
            return None
        result = webview.windows[0].create_file_dialog(
            webview.FOLDER_DIALOG,
            directory="",
            allow_multiple=False,
        )
        if result and len(result) > 0:
            return result[0]
    except Exception as e:
        logger.warning("folder dialog failed: %s", e)
    return None


def shutdown_webview() -> None:
    try:
        import webview

        for w in list(webview.windows):
            try:
                w.destroy()
            except Exception:
                pass
    except Exception:
        pass
