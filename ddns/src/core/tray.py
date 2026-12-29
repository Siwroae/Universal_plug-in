"""System tray icon — works independently of any UI framework."""

import threading
from collections.abc import Callable

import pystray
from PIL import Image, ImageDraw

from src.utils.runtime import get_resource_paths


def _create_fallback_icon(size: int = 64) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((4, 4, size - 4, size - 4), fill=(0, 122, 255, 255))
    draw.text((size // 2 - 8, size // 2 - 10), "D", fill=(255, 255, 255, 255))
    return img


def load_icon() -> Image.Image:
    for filename in ("app.ico", "app.png"):
        for path in get_resource_paths(filename):
            if path.exists():
                try:
                    return Image.open(path).convert("RGBA")
                except OSError:
                    continue
    return _create_fallback_icon()


class TrayIcon:
    def __init__(self, on_show: Callable[[], None], on_quit: Callable[[], None]) -> None:
        self._on_show = on_show
        self._on_quit = on_quit
        self._icon: pystray.Icon | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        menu = pystray.Menu(
            pystray.MenuItem("显示主窗口", self._handle_show, default=True),
            pystray.MenuItem("退出", self._handle_quit),
        )
        self._icon = pystray.Icon("DynamicDDNS", load_icon(), "动态 DDNS", menu)
        self._thread = threading.Thread(target=self._icon.run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._icon:
            self._icon.stop()
            self._icon = None

    def notify(self, title: str, message: str) -> None:
        if self._icon:
            try:
                self._icon.notify(message, title)
            except Exception:
                pass

    def _handle_show(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        self._on_show()

    def _handle_quit(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        self._on_quit()
        self.stop()
