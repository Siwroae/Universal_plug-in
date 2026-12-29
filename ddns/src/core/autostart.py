"""Windows startup autostart management."""

import sys
from pathlib import Path

APP_NAME = "DynamicDDNS"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_ROOT = Path(__file__).resolve().parent.parent.parent


def _get_launch_command(minimized: bool = False) -> str:
    if getattr(sys, "frozen", False):
        cmd = f'"{Path(sys.executable).resolve()}"'
    else:
        main_py = _ROOT / "main.py"
        cmd = f'"{Path(sys.executable).resolve()}" "{main_py.resolve()}"'
    if minimized:
        cmd += " --minimized"
    return cmd


def is_autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool, minimized: bool = False) -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "仅支持 Windows 系统"

    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _get_launch_command(minimized))
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True, "已开启开机自启" if enabled else "已关闭开机自启"
    except OSError as exc:
        return False, f"设置失败: {exc}"
