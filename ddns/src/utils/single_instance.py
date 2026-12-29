"""单实例锁 —— 防止程序多开."""

import logging
import os
import sys
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

_LOCK_FILE: Path | None = None


def acquire(lock_name: str = "DynamicDDNS") -> bool:
    """尝试获取单实例锁.

    Windows 上使用命名互斥体，其他平台使用锁文件。
    如果已有实例在运行则返回 False，并在控制台输出提示。
    """
    global _LOCK_FILE

    if sys.platform == "win32":
        return _acquire_win32(lock_name)

    return _acquire_lockfile(lock_name)


def _acquire_win32(name: str) -> bool:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPCVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE

    mutex_name = f"Global\\{name}_SingleInstance"
    handle = kernel32.CreateMutexW(None, True, mutex_name)
    error = kernel32.GetLastError()

    if not handle:
        logger.warning("CreateMutexW 失败 (error=%d)，跳过单实例检查", error)
        return True

    if error == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        _show_already_running()
        return False

    return True


def _acquire_lockfile(name: str) -> bool:
    global _LOCK_FILE

    lock_dir = Path(tempfile.gettempdir())
    _LOCK_FILE = lock_dir / f".{name}.lock"

    try:
        import fcntl

        fd = os.open(str(_LOCK_FILE), os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (IOError, OSError):
            os.close(fd)
            _show_already_running()
            return False

        # 写入进程 ID
        os.write(fd, str(os.getpid()).encode())
        # 保持 fd 打开以维持锁
        _lock_fd = fd
        return True
    except ImportError:
        # Windows 不会走到这里，仅用于 Linux/macOS 回退
        if _LOCK_FILE.exists():
            try:
                pid = int(_LOCK_FILE.read_text().strip())
                os.kill(pid, 0)  # 检查进程是否存在
                _show_already_running()
                return False
            except (ValueError, OSError):
                pass
        _LOCK_FILE.write_text(str(os.getpid()))
        return True


def _show_already_running() -> None:
    msg = "Dynamic DDNS 已在运行中，请检查系统托盘图标。"
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, "提示", 0x40)
    except Exception:
        print(msg)
