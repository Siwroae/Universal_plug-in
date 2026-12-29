"""栏目结果缓存：成功的一页在本地留 5 分钟，失败不写入。"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from typing import Any

from src.core.config import app_dir

_lock = threading.Lock()
_cache: dict[str, tuple[float, dict[str, Any]]] = {}
TTL = 300.0
MAX_KEYS = 40


def _path():
    return app_dir() / "search_cache.json"


def make_key(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _load_disk() -> dict[str, tuple[float, dict[str, Any]]]:
    path = _path()
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, tuple[float, dict[str, Any]]] = {}
    now = time.time()
    for key, row in raw.items():
        if not isinstance(row, list) or len(row) != 2:
            continue
        ts, data = row
        if not isinstance(data, dict):
            continue
        try:
            stamp = float(ts)
        except (TypeError, ValueError):
            continue
        if now - stamp > TTL:
            continue
        out[str(key)] = (stamp, data)
    return out


def _save_disk(data: dict[str, tuple[float, dict[str, Any]]]) -> None:
    payload = {key: [ts, value] for key, (ts, value) in data.items()}
    path = _path()
    try:
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def get(key: str) -> dict[str, Any] | None:
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] <= TTL:
            return hit[1]
        if hit:
            _cache.pop(key, None)
        disk = _load_disk()
        found = disk.get(key)
        if not found:
            return None
        _cache[key] = found
        return found[1]


def put(key: str, data: dict[str, Any]) -> None:
    with _lock:
        _cache[key] = (time.time(), data)
        disk = _load_disk()
        disk[key] = _cache[key]
        if len(disk) > MAX_KEYS:
            oldest = sorted(disk.items(), key=lambda kv: kv[1][0])[: len(disk) - MAX_KEYS]
            for old_key, _ in oldest:
                disk.pop(old_key, None)
                _cache.pop(old_key, None)
        _save_disk(disk)
