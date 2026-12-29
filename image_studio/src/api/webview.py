"""pywebview desktop window launcher."""

from __future__ import annotations

import logging
import socket
import threading
from typing import Any, Callable

logger = logging.getLogger(__name__)

_shutting_down = False
_window: Any = None
_on_closed: Callable[[], None] | None = None
_closed_once = threading.Event()


def find_free_port(start: int = 8785) -> int:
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
    """Block on main thread until window closes. Return True if webview ran."""
    global _shutting_down, _window, _on_closed
    _shutting_down = False
    _on_closed = on_closed
    _closed_once.clear()
    url = f"http://127.0.0.1:{port}"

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
        _window = webview.create_window(
            title,
            url,
            width=1280,
            height=860,
            min_size=(1024, 700),
        )

        try:
            _window.events.closed += _fire_closed
        except Exception:
            pass

        webview.start()
        _fire_closed()
        return True
    except Exception as e:
        logger.warning("webview failed: %s, opening browser", e)
        import webbrowser

        webbrowser.open(url)
        return False


def open_folder_dialog(title: str = "选择文件夹") -> str | None:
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


def open_files_dialog(title: str = "选择图片") -> list[str]:
    try:
        import webview

        if not webview.windows:
            return []
        result = webview.windows[0].create_file_dialog(
            webview.OPEN_DIALOG,
            allow_multiple=True,
            file_types=(
                "图片文件 (*.jpg;*.jpeg;*.png;*.webp;*.bmp;*.tif;*.tiff;*.gif)",
                "所有文件 (*.*)",
            ),
        )
        if result:
            return list(result)
    except Exception as e:
        logger.warning("file dialog failed: %s", e)
    return []


def shutdown_webview() -> None:
    global _shutting_down
    _shutting_down = True
    try:
        import webview

        for w in list(webview.windows):
            try:
                w.destroy()
            except Exception:
                pass
    except Exception:
        pass
