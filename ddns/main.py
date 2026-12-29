"""动态 DDNS 客户端 — 入口."""

import io
import os
import sys
import threading

import uvicorn

from src.api.server import AppState, create_app
from src.api.webview import find_free_port, launch_webview, shutdown_webview
from src.core.config import save_config
from src.core.ip_detector import get_public_ip
from src.core.service import DDNSService
from src.core.tray import TrayIcon
from src.utils.single_instance import acquire


def main() -> None:
    if sys.stdout is None:
        sys.stdout = io.TextIOWrapper(open(os.devnull, "wb"), encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = io.TextIOWrapper(open(os.devnull, "wb"), encoding="utf-8")

    if not acquire():
        return

    server_only = "--server" in sys.argv
    start_minimized = "--minimized" in sys.argv

    state = AppState()
    app = create_app(state)
    config = state.config

    try:
        ip = get_public_ip()
        state.public_ip = ip
        state.ip_error = None
    except Exception as e:
        state.ip_error = str(e)

    port = config["settings"].get("web_port", 8080)
    if not server_only:
        port = find_free_port(port)
    host = "0.0.0.0" if config["settings"].get("web_bind_lan", False) else "127.0.0.1"
    url = f"http://localhost:{port}"

    shutdown_event = threading.Event()

    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="error", access_log=False))

    def _run_server():
        server.run()

    def on_show() -> None:
        try:
            import webview
            if webview.windows:
                w = webview.windows[0]
                w.show()
                return
        except Exception:
            pass
        import webbrowser
        webbrowser.open(url)

    def on_quit() -> None:
        shutdown_event.set()
        server.should_exit = True
        shutdown_webview()

    tray: TrayIcon | None = None
    if config["settings"].get("minimize_to_tray", True):
        tray = TrayIcon(on_show=on_show, on_quit=on_quit)
        tray.start()

    def _on_ip_detected(ip: str) -> None:
        state.public_ip = ip
        state.ip_error = None

    def _persist() -> None:
        save_config(state.config)

    state.service = DDNSService(
        log_callback=state.log,
        ip_callback=_on_ip_detected,
        persist_callback=_persist,
    )
    state.service.set_tasks(config["tasks"])
    if config["settings"].get("auto_start_service", True):
        state.service.start()

    # 同步开机自启注册表与配置（配置为真时确保已写入）
    if config["settings"].get("boot_autostart"):
        try:
            from src.core.autostart import set_autostart

            set_autostart(
                True,
                minimized=bool(config["settings"].get("start_minimized", False)),
            )
        except Exception:
            pass

    # 配置要求启动时最小化时，即使未传 CLI 参数也生效
    if config["settings"].get("start_minimized"):
        start_minimized = True

    server_thread = threading.Thread(target=_run_server, daemon=True)
    server_thread.start()

    print(f"\n  动态 DDNS 已启动\n  本地: {url}\n")

    if not server_only and not start_minimized:
        webview_ok = launch_webview("动态 DDNS", port, minimize_to_tray=config["settings"].get("minimize_to_tray", True))
    else:
        webview_ok = False

    if not webview_ok:
        try:
            shutdown_event.wait()
        except KeyboardInterrupt:
            pass

    if state.service:
        state.service.stop()
    save_config(state.config)
    server.should_exit = True
    if tray:
        tray.stop()
    server_thread.join(timeout=5)
    print("  已退出")


if __name__ == "__main__":
    main()
