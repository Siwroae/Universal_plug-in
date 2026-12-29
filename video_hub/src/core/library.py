"""收藏夹（保存元数据，播放仍走官方嵌入/原站）。"""

from __future__ import annotations

import json
import threading
import time
from typing import Any

from src.core.config import library_path

_lib_lock = threading.Lock()


def load_library() -> list[dict[str, Any]]:
    path = library_path()
    if not path.exists():
        return []
    try:
        with _lib_lock:
            data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_library(items: list[dict[str, Any]]) -> None:
    with _lib_lock:
        library_path().write_text(json.dumps(items[:2000], ensure_ascii=False, indent=2), encoding="utf-8")


def upsert(item: dict[str, Any], category_name: str = "") -> dict[str, Any]:
    record = {
        "id": f"{item.get('source')}:{item.get('id')}",
        "source": item.get("source"),
        "title": item.get("title"),
        "author": item.get("author") or "",
        "thumb": item.get("thumb") or "",
        "page_url": item.get("page_url") or "",
        "embed_url": item.get("embed_url") or "",
        "media_url": item.get("media_url") or "",
        "duration": item.get("duration") or 0,
        "category": category_name or item.get("category") or "未分类",
        "region": item.get("region") or "",
        "saved_at": int(time.time()),
    }
    items = load_library()
    items = [x for x in items if x.get("id") != record["id"]]
    items.insert(0, record)
    save_library(items)
    return record


def delete_record(record_id: str) -> None:
    save_library([x for x in load_library() if x.get("id") != record_id])
