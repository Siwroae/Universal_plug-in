"""磁盘图片缓存，避免重复拉取导致卡顿。"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from src.core import config

_lock = threading.Lock()
MAX_BYTES = 400 * 1024 * 1024
TTL_SEC = 7 * 24 * 3600


@dataclass
class CacheHit:
    path: Path
    mime: str


def cache_dir() -> Path:
    root = config.app_dir() / "img_cache"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _key(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8", errors="ignore")).hexdigest()


def _meta_path(url: str) -> Path:
    return cache_dir() / f"{_key(url)}.json"


def _bin_path(url: str) -> Path:
    return cache_dir() / f"{_key(url)}.bin"


def get(url: str) -> CacheHit | None:
    meta = _meta_path(url)
    blob = _bin_path(url)
    if not meta.is_file() or not blob.is_file():
        return None
    try:
        info = json.loads(meta.read_text(encoding="utf-8"))
        saved = float(info.get("ts") or 0)
        if time.time() - saved > TTL_SEC:
            return None
        mime = str(info.get("mime") or "image/jpeg")
        if blob.stat().st_size <= 0:
            return None
        return CacheHit(path=blob, mime=mime)
    except Exception:
        return None


def put(url: str, data: bytes, mime: str) -> CacheHit | None:
    if not data or len(data) > 20 * 1024 * 1024:
        return None
    blob = _bin_path(url)
    meta = _meta_path(url)
    tmp = blob.with_suffix(".tmp")
    try:
        tmp.write_bytes(data)
        tmp.replace(blob)
        meta.write_text(
            json.dumps({"ts": time.time(), "mime": mime or "image/jpeg", "url": url[:300]}, ensure_ascii=False),
            encoding="utf-8",
        )
        evict_if_needed()
        return CacheHit(path=blob, mime=mime or "image/jpeg")
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass
        return None


def evict_if_needed() -> None:
    with _lock:
        files = list(cache_dir().glob("*.bin"))
        now = time.time()
        items: list[tuple[float, int, Path]] = []
        total = 0
        for path in files:
            try:
                st = path.stat()
                if now - st.st_mtime > TTL_SEC:
                    path.unlink(missing_ok=True)
                    path.with_suffix(".json").unlink(missing_ok=True)
                    continue
                items.append((st.st_mtime, st.st_size, path))
                total += st.st_size
            except Exception:
                continue
        if total <= MAX_BYTES:
            return
        items.sort(key=lambda x: x[0])
        for mtime, size, path in items:
            if total <= MAX_BYTES * 0.8:
                break
            try:
                path.unlink(missing_ok=True)
                path.with_suffix(".json").unlink(missing_ok=True)
                total -= size
            except Exception:
                continue
