"""关闭窗口后留在托盘，轮换和下载继续运行。"""

from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes
from pathlib import Path

from src.core.config import load_config, save_config

_show = threading.Event()
_quit = threading.Event()
_tray_started = False
_window = None
_WM_TRAY = 0x0400 + 21
_WM_LBUTTONUP = 0x0202
_WM_RBUTTONUP = 0x0205
_WM_COMMAND = 0x0111
_NIM_ADD = 0
_NIM_DELETE = 2
_NIF_MESSAGE = 1
_NIF_ICON = 2
_NIF_TIP = 4
_IDI_APPLICATION = 32512
_IMAGE_ICON = 1
_LR_LOADFROMFILE = 0x0010
_MF_STRING = 0
_TPM_RETURNCMD = 0x0100
_ID_SHOW = 1001
_ID_QUIT = 1002


def enabled() -> bool:
    return bool(load_config().get("run_in_background", True))


def set_enabled(value: bool) -> bool:
    save_config({"run_in_background": bool(value)})
    return enabled()


def bind_window(window) -> None:
    global _window
    _window = window


def request_show() -> None:
    _show.set()


def request_quit() -> None:
    _quit.set()
    window = _window
    if window is not None:
        try:
            window.destroy()
        except Exception:
            pass


def should_hide_on_close() -> bool:
    return enabled() and not _quit.is_set()


def hide_window() -> None:
    window = _window
    if window is None:
        return
    try:
        window.hide()
    except Exception:
        pass


def show_window() -> None:
    window = _window
    if window is None:
        return
    try:
        window.show()
        window.restore()
    except Exception:
        pass


def watch_show() -> None:
    while not _quit.is_set():
        if _show.wait(0.4):
            _show.clear()
            show_window()


def _icon_path() -> Path | None:
    roots = []
    if getattr(sys, "frozen", False):
        roots.append(Path(sys.executable).resolve().parent)
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            roots.append(Path(meipass))
    roots.append(Path(__file__).resolve().parents[2])
    for root in roots:
        for rel in ("resources/app.ico", "app.ico"):
            path = root / rel
            if path.is_file():
                return path
    return None


def signal_existing() -> None:
    if sys.platform != "win32":
        return
    handle = ctypes.windll.kernel32.OpenEventW(0x0002, False, "Local\\WallpaperHubShow")
    if handle:
        ctypes.windll.kernel32.SetEvent(handle)
        ctypes.windll.kernel32.CloseHandle(handle)


def listen_for_show() -> None:
    if sys.platform != "win32":
        return

    def _wait() -> None:
        handle = ctypes.windll.kernel32.CreateEventW(None, False, False, "Local\\WallpaperHubShow")
        if not handle:
            return
        while not _quit.is_set():
            if ctypes.windll.kernel32.WaitForSingleObject(handle, 400) == 0:
                request_show()

    threading.Thread(target=_wait, name="wallpaper-activate", daemon=True).start()


def start_tray() -> None:
    global _tray_started
    if _tray_started or sys.platform != "win32":
        return
    _tray_started = True
    threading.Thread(target=_tray_loop, name="wallpaper-tray", daemon=True).start()
    threading.Thread(target=watch_show, name="wallpaper-show", daemon=True).start()


def _tray_loop() -> None:
    user32 = ctypes.windll.user32
    shell32 = ctypes.windll.shell32
    kernel32 = ctypes.windll.kernel32

    wndproc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class NOTIFYICONDATA(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("hWnd", wintypes.HWND),
            ("uID", wintypes.UINT),
            ("uFlags", wintypes.UINT),
            ("uCallbackMessage", wintypes.UINT),
            ("hIcon", wintypes.HICON),
            ("szTip", wintypes.WCHAR * 128),
        ]

    icon = 0
    path = _icon_path()
    if path:
        icon = user32.LoadImageW(None, str(path), _IMAGE_ICON, 0, 0, _LR_LOADFROMFILE)
    if not icon:
        icon = user32.LoadIconW(None, _IDI_APPLICATION)

    hwnd_holder = {"hwnd": None}

    def show_menu(hwnd) -> None:
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, _MF_STRING, _ID_SHOW, "打开 Wallpaper Hub")
        user32.AppendMenuW(menu, _MF_STRING, _ID_QUIT, "退出")
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        user32.SetForegroundWindow(hwnd)
        command = user32.TrackPopupMenu(menu, _TPM_RETURNCMD, point.x, point.y, 0, hwnd, None)
        user32.DestroyMenu(menu)
        if command == _ID_SHOW:
            request_show()
        elif command == _ID_QUIT:
            request_quit()

    @wndproc_type
    def wndproc(hwnd, msg, wparam, lparam):
        if msg == _WM_TRAY:
            if lparam == _WM_LBUTTONUP:
                request_show()
            elif lparam == _WM_RBUTTONUP:
                show_menu(hwnd)
            return 0
        if msg == _WM_COMMAND:
            if wparam == _ID_SHOW:
                request_show()
            elif wparam == _ID_QUIT:
                request_quit()
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    class WNDCLASS(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", wndproc_type),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    class_name = "WallpaperHubTray"
    hinstance = kernel32.GetModuleHandleW(None)
    wndclass = WNDCLASS()
    wndclass.lpfnWndProc = wndproc
    wndclass.hInstance = hinstance
    wndclass.lpszClassName = class_name
    user32.RegisterClassW(ctypes.byref(wndclass))
    hwnd = user32.CreateWindowExW(0, class_name, "Wallpaper Hub", 0, 0, 0, 0, 0, None, None, hinstance, None)
    hwnd_holder["hwnd"] = hwnd

    data = NOTIFYICONDATA()
    data.cbSize = ctypes.sizeof(NOTIFYICONDATA)
    data.hWnd = hwnd
    data.uID = 1
    data.uFlags = _NIF_MESSAGE | _NIF_ICON | _NIF_TIP
    data.uCallbackMessage = _WM_TRAY
    data.hIcon = icon
    data.szTip = "Wallpaper Hub"
    shell32.Shell_NotifyIconW(_NIM_ADD, ctypes.byref(data))

    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
        if _quit.is_set():
            break
    shell32.Shell_NotifyIconW(_NIM_DELETE, ctypes.byref(data))
