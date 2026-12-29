"""pywebview 桌面窗口启动器.

webview.start() 必须在主线程调用，此模块提供辅助函数。
"""

import logging
import socket

logger = logging.getLogger(__name__)

_shutting_down = False


def find_free_port(start: int = 8080) -> int:
    for port in range(start, start + 100):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return 8080


def launch_webview(title: str, port: int, minimize_to_tray: bool = True) -> bool:
    """在主线程创建 webview 窗口并启动 GUI 事件循环.

    如果 webview 不可用或启动失败，回退到系统浏览器，返回 False。
    成功后阻塞当前线程直到所有窗口被销毁，返回 True。

    minimize_to_tray 为 True 时，点击关闭按钮会隐藏窗口到托盘而不是退出。
    """
    global _shutting_down
    _shutting_down = False
    url = f"http://localhost:{port}"

    try:
        import webview
    except ImportError:
        logger.warning("pywebview 未安装，使用浏览器打开")
        import webbrowser
        webbrowser.open(url)
        return False

    try:
        window = webview.create_window(title, url, width=1100, height=760, min_size=(900, 600))

        if minimize_to_tray:
            def _on_closing():
                if _shutting_down:
                    return True  # 托盘退出，允许真正关闭
                logger.debug("关闭到托盘: 隐藏窗口")
                window.hide()
                return False  # 用户点 X，隐藏到托盘

            window.events.closing += _on_closing

        webview.start()
        return True
    except Exception as e:
        logger.warning("webview 启动失败: %s，使用浏览器打开", e)
        import webbrowser
        webbrowser.open(url)
        return False


def shutdown_webview() -> None:
    """强制关闭所有 webview 窗口，绕过「关闭到托盘」拦截."""
    global _shutting_down
    _shutting_down = True
    try:
        import webview
        for w in list(webview.windows):
            w.destroy()
    except Exception:
        pass
