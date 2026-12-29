"""Application configuration management."""

import json
import os
import shutil
import sys
import uuid
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path

from src.core.models import AppConfig, AppSettings, TaskDict

LogCallback = Callable[[str], None]

_ROOT = Path(__file__).resolve().parent.parent.parent


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return _ROOT / "data"


def _legacy_app_dir() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / "DynamicDDNS"


def get_config_path() -> Path:
    app_dir = get_app_dir()
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir / "config.json"


def _migrate_legacy_config(target: Path) -> bool:
    legacy = _legacy_app_dir() / "config.json"
    if not legacy.exists() or target.exists():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(legacy, target)
    return True


def default_settings() -> AppSettings:
    return {
        "minimize_to_tray": True,
        "start_minimized": False,
        "auto_start_service": True,
        "boot_autostart": False,
        "web_port": 8080,
        "web_bind_lan": False,
        "web_auth": False,
        "web_username": "admin",
        "web_password": "8c6976e5b5410415bde908bd4dee15dfb167a9c873fc4bb8a81f6f2ab448a918",
    }


DEFAULT_CONFIG: AppConfig = {
    "tasks": [],
    "settings": default_settings(),
}


def load_config() -> AppConfig:
    path = get_config_path()
    if not path.exists():
        if _migrate_legacy_config(path):
            pass
        else:
            return deepcopy(DEFAULT_CONFIG)
    try:
        with open(path, encoding="utf-8") as file:
            data: AppConfig = json.load(file)
        if "tasks" not in data:
            data["tasks"] = []
        if "settings" not in data:
            data["settings"] = default_settings()
        else:
            defaults = default_settings()
            for key, value in defaults.items():
                if key not in data["settings"]:
                    data["settings"][key] = value
            if not data["settings"].get("web_password"):
                data["settings"]["web_password"] = defaults["web_password"]
        return data
    except (json.JSONDecodeError, OSError):
        return deepcopy(DEFAULT_CONFIG)


def save_config(app_config: AppConfig) -> None:
    path = get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(app_config, file, ensure_ascii=False, indent=2)


def create_task(
    name: str,
    provider: str,
    provider_config: dict[str, str],
    interval: int = 300,
    enabled: bool = True,
) -> TaskDict:
    return {
        "id": str(uuid.uuid4()),
        "name": name,
        "provider": provider,
        "config": provider_config,
        "interval": max(60, int(interval)),
        "enabled": enabled,
        "last_ip": "",
        "last_update": "",
        "last_status": "",
    }
