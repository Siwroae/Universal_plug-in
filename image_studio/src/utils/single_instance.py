"""Ensure only one instance of the app is running."""

from __future__ import annotations

import atexit
import os
import sys
from pathlib import Path

_lock_file = None
_lock_path: Path | None = None
_released = False


def _lock_file_path(name: str) -> Path:
    if getattr(sys, "frozen", False):
        lock_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / name
        lock_dir.mkdir(parents=True, exist_ok=True)
        return lock_dir / f".{name}.lock"
    return Path.cwd() / f".{name}.lock"


def release() -> None:
    """Release the single-instance lock immediately."""
    global _lock_file, _released
    if _released:
        return
    _released = True
    if _lock_file is None:
        return
    try:
        if sys.platform == "win32":
            import msvcrt

            try:
                msvcrt.locking(_lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            except Exception:
                pass
        else:
            import fcntl

            try:
                fcntl.flock(_lock_file.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
    except Exception:
        pass
    try:
        _lock_file.close()
    except Exception:
        pass
    _lock_file = None
    if _lock_path is not None:
        try:
            _lock_path.unlink(missing_ok=True)
        except Exception:
            pass


def acquire(name: str = "ImageStudio") -> bool:
    """Return True if this is the only instance, False otherwise."""
    global _lock_file, _lock_path, _released
    _released = False
    _lock_path = _lock_file_path(name)

    try:
        if sys.platform == "win32":
            import msvcrt

            _lock_file = open(_lock_path, "a+b")
            try:
                msvcrt.locking(_lock_file.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                _lock_file.close()
                _lock_file = None
                return False
        else:
            import fcntl

            _lock_file = open(_lock_path, "a+")
            try:
                fcntl.flock(_lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                _lock_file.close()
                _lock_file = None
                return False

        atexit.register(release)
        return True
    except Exception:
        return True
