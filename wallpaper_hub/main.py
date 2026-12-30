"""Wallpaper Hub — 壁纸聚合工具入口."""

from __future__ import annotations

import io
import os
import sys
import threading
import time

import uvicorn

from src.api.server import create_app
from src.api.webview import find_free_port, launch_webview, shutdown_webview
from src.core import rotation
from src.utils.single_instance import acquire, release


def _force_quit(code: int = 0) -> None:
    try:
        release()
    except Exception:
        pass
    os._exit(code)


def main() -> None:
    if sys.stdout is None:
        sys.stdout = io.TextIOWrapper(open(os.devnull, "wb"), encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = io.TextIOWrapper(open(os.devnull, "wb"), encoding="utf-8")

    if not acquire("WallpaperHub"):
        from src.core.background import signal_existing
        signal_existing()
        return

    server_only = "--server" in sys.argv
    app = create_app()
    port = find_free_port(8790)
    host = "127.0.0.1"
    url = f"http://{host}:{port}"

    shutdown_event = threading.Event()
    server = uvicorn.Server(
        uvicorn.Config(app, host=host, port=port, log_level="error", access_log=False)
    )

    def _run_server() -> None:
        try:
            server.run()
        except Exception:
            pass

    def _request_shutdown() -> None:
        shutdown_event.set()
        try:
            server.should_exit = True
        except Exception:
            pass
        try:
            server.force_exit = True  # type: ignore[attr-defined]
        except Exception:
            pass

    server_thread = threading.Thread(target=_run_server, daemon=True, name="uvicorn")
    server_thread.start()

    for _ in range(50):
        if not server_thread.is_alive():
            break
        try:
            import socket

            with socket.create_connection((host, port), timeout=0.05):
                break
        except OSError:
            time.sleep(0.05)

    print(f"\n  Wallpaper Hub 已启动\n  本地: {url}\n")

    try:
        if not server_only:
            rotation.start()
            from src.core import background
            background.listen_for_show()
            webview_ok = launch_webview(
                "Wallpaper Hub 壁纸聚合",
                port,
                on_closed=_request_shutdown,
            )
            if not webview_ok:
                try:
                    shutdown_event.wait()
                except KeyboardInterrupt:
                    pass
        else:
            try:
                shutdown_event.wait()
            except KeyboardInterrupt:
                pass
    finally:
        _request_shutdown()
        try:
            shutdown_webview()
        except Exception:
            pass
        server_thread.join(timeout=1.5)
        print("  已退出")
        if not server_only:
            _force_quit(0)
        release()


if __name__ == "__main__":
    main()
