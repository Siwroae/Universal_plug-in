"""壁纸收藏：在线作品和本机图库都可以收藏，并按分组轮换。"""

from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path
from typing import Any

from src.core.config import app_dir, load_config
from src.core.library import _atomic_json, download_one, load_library, record_key
from src.core.policy import approved

_lock = threading.RLock()
_DEFAULT_GROUP = "default"
_ROTATION = {"enabled": False, "minutes": 30, "start_hour": 0, "end_hour": 24}


def _path() -> Path:
    return app_dir() / "favorites.json"


def _blank() -> dict[str, Any]:
    return {
        "groups": [{"id": _DEFAULT_GROUP, "name": "默认收藏", "rotation": dict(_ROTATION)}],
        "items": [],
    }


def _read() -> dict[str, Any]:
    path = _path()
    if not path.exists():
        return _blank()
    try:
        import json
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _blank()
    if not isinstance(data, dict):
        return _blank()
    groups = data.get("groups") if isinstance(data.get("groups"), list) else []
    items = data.get("items") if isinstance(data.get("items"), list) else []
    clean_groups = []
    seen = set()
    for group in groups:
        if not isinstance(group, dict):
            continue
        gid = str(group.get("id") or "").strip()
        name = str(group.get("name") or "").strip()
        if not gid or not name or gid in seen:
            continue
        rotation = group.get("rotation") if isinstance(group.get("rotation"), dict) else {}
        clean_groups.append({
            "id": gid,
            "name": name[:40],
            "rotation": {
                "enabled": bool(rotation.get("enabled")),
                "minutes": int(rotation.get("minutes") or 30),
                "start_hour": int(rotation.get("start_hour") or 0),
                "end_hour": int(rotation.get("end_hour") if rotation.get("end_hour") is not None else 24),
            },
        })
        seen.add(gid)
    if _DEFAULT_GROUP not in seen:
        clean_groups.insert(0, {"id": _DEFAULT_GROUP, "name": "默认收藏", "rotation": dict(_ROTATION)})
    clean_items = [item for item in items if isinstance(item, dict) and item.get("id")]
    return {"groups": clean_groups, "items": clean_items}


def _write(data: dict[str, Any]) -> None:
    _atomic_json(_path(), data)


def adult_allowed() -> bool:
    cfg = load_config()
    return str(cfg.get("purity") or "") == "nsfw" and bool(str(cfg.get("wallhaven_api_key") or "").strip())


def _item_id(item: dict[str, Any]) -> str:
    ident = str(item.get("id") or "").strip()
    if item.get("path") and ":" in ident:
        return ident
    try:
        return record_key(item)
    except ValueError:
        source = str(item.get("source") or "local").strip() or "local"
        if not ident:
            raise ValueError("缺少图片来源或 ID")
        return ident if ident.startswith(f"{source}:") else f"{source}:{ident}"


def _snapshot(item: dict[str, Any]) -> dict[str, Any]:
    source = str(item.get("source") or "").strip()
    if source == "local" or item.get("path"):
        path = str(item.get("path") or "")
        if not path or not Path(path).is_file():
            raise ValueError("本机壁纸文件不存在")
        return {
            "id": _item_id({**item, "source": source or "local"}),
            "source": source or "local",
            "origin": item.get("origin") or source or "local",
            "title": str(item.get("title") or Path(path).stem),
            "thumb": "",
            "url": str(item.get("url") or ""),
            "page_url": str(item.get("page_url") or ""),
            "path": path,
            "width": int(item.get("width") or 0),
            "height": int(item.get("height") or 0),
            "tags": list(item.get("tags") or []),
            "category": str(item.get("category") or "收藏"),
            "nsfw": bool(item.get("nsfw")),
            "author": str(item.get("author") or ""),
            "license": str(item.get("license") or ""),
            "license_url": str(item.get("license_url") or ""),
            "attribution": str(item.get("attribution") or ""),
        }
    if not approved(item, allow_nsfw=adult_allowed()):
        raise ValueError("这张图未通过准入，不能收藏")
    return {
        "id": _item_id(item),
        "source": source,
        "origin": item.get("origin") or source,
        "title": str(item.get("title") or ""),
        "thumb": str(item.get("thumb") or ""),
        "url": str(item.get("url") or ""),
        "page_url": str(item.get("page_url") or ""),
        "path": "",
        "width": int(item.get("width") or 0),
        "height": int(item.get("height") or 0),
        "tags": list(item.get("tags") or []),
        "category": str(item.get("category") or "收藏"),
        "nsfw": bool(item.get("nsfw")),
        "author": str(item.get("author") or ""),
        "license": str(item.get("license") or ""),
        "license_url": str(item.get("license_url") or ""),
        "attribution": str(item.get("attribution") or ""),
    }


def _attach_local(item: dict[str, Any]) -> dict[str, Any]:
    row = dict(item)
    if row.get("path") and Path(str(row["path"])).is_file():
        row["downloaded"] = True
        return row
    try:
        key = record_key(row) if row.get("source") != "local" else row["id"]
    except ValueError:
        key = str(row.get("id") or "")
    for local in load_library():
        if local.get("id") == key or local.get("id") == row.get("id"):
            if local.get("path") and Path(str(local["path"])).is_file():
                row["path"] = local["path"]
                row["width"] = local.get("width") or row.get("width") or 0
                row["height"] = local.get("height") or row.get("height") or 0
                row["downloaded"] = True
                return row
    row["downloaded"] = False
    return row


def snapshot() -> dict[str, Any]:
    with _lock:
        data = _read()
        allow = adult_allowed()
        items = []
        for item in data["items"]:
            if item.get("nsfw") and not allow:
                continue
            items.append(_attach_local(item))
        return {"groups": data["groups"], "items": items}


def add(item: dict[str, Any], group_id: str = _DEFAULT_GROUP) -> dict[str, Any]:
    row = _snapshot(item)
    with _lock:
        data = _read()
        groups = {group["id"] for group in data["groups"]}
        target = group_id if group_id in groups else _DEFAULT_GROUP
        for old in data["items"]:
            if old["id"] == row["id"]:
                membership = list(old.get("groups") or [])
                if target not in membership:
                    membership.append(target)
                old.update(row)
                old["groups"] = membership
                _write(data)
                return _attach_local(old)
        row["groups"] = [target]
        row["saved_at"] = int(time.time())
        data["items"].insert(0, row)
        _write(data)
        return _attach_local(row)


def remove(item_id: str) -> None:
    with _lock:
        data = _read()
        data["items"] = [item for item in data["items"] if item.get("id") != item_id]
        _write(data)


def set_groups(item_id: str, group_ids: list[str]) -> dict[str, Any]:
    with _lock:
        data = _read()
        known = {group["id"] for group in data["groups"]}
        chosen = [gid for gid in group_ids if gid in known]
        if not chosen:
            chosen = [_DEFAULT_GROUP]
        for item in data["items"]:
            if item.get("id") == item_id:
                item["groups"] = chosen
                _write(data)
                return _attach_local(item)
        raise ValueError("收藏记录不存在")


def create_group(name: str) -> dict[str, Any]:
    title = (name or "").strip()
    if not title:
        raise ValueError("分组名称不能为空")
    with _lock:
        data = _read()
        if any(group["name"] == title for group in data["groups"]):
            raise ValueError("已有同名分组")
        group = {"id": uuid.uuid4().hex[:12], "name": title[:40], "rotation": dict(_ROTATION)}
        data["groups"].append(group)
        _write(data)
        return group


def rename_group(group_id: str, name: str) -> dict[str, Any]:
    title = (name or "").strip()
    if not title:
        raise ValueError("分组名称不能为空")
    with _lock:
        data = _read()
        if any(group["name"] == title and group["id"] != group_id for group in data["groups"]):
            raise ValueError("已有同名分组")
        for group in data["groups"]:
            if group["id"] == group_id:
                group["name"] = title[:40]
                _write(data)
                return group
        raise ValueError("分组不存在")


def delete_group(group_id: str) -> None:
    if group_id == _DEFAULT_GROUP:
        raise ValueError("默认收藏不能删除")
    with _lock:
        data = _read()
        if not any(group["id"] == group_id for group in data["groups"]):
            raise ValueError("分组不存在")
        data["groups"] = [group for group in data["groups"] if group["id"] != group_id]
        for item in data["items"]:
            groups = [gid for gid in item.get("groups") or [] if gid != group_id]
            item["groups"] = groups or [_DEFAULT_GROUP]
        _write(data)


def configure_rotation(group_id: str, enabled: bool, minutes: int, start_hour: int, end_hour: int) -> dict[str, Any]:
    if not 1 <= minutes <= 1440:
        raise ValueError("轮换间隔应为 1–1440 分钟")
    if not 0 <= start_hour <= 23 or not 0 <= end_hour <= 24:
        raise ValueError("开始小时应为 0–23，结束小时应为 0–24")
    with _lock:
        data = _read()
        found = None
        for group in data["groups"]:
            if group["id"] == group_id:
                group["rotation"] = {
                    "enabled": bool(enabled),
                    "minutes": minutes,
                    "start_hour": start_hour,
                    "end_hour": end_hour,
                }
                found = group
            elif enabled:
                group["rotation"]["enabled"] = False
        if not found:
            raise ValueError("分组不存在")
        _write(data)
        return found


def active_rotation() -> dict[str, Any] | None:
    with _lock:
        for group in _read()["groups"]:
            if group["rotation"].get("enabled"):
                return group
    return None


def rotation_items(group_id: str) -> list[dict[str, Any]]:
    allow = adult_allowed()
    with _lock:
        rows = []
        for item in _read()["items"]:
            if group_id not in (item.get("groups") or []):
                continue
            if item.get("nsfw") and not allow:
                continue
            rows.append(dict(item))
        return rows


def admit(item: dict[str, Any]) -> dict[str, Any]:
    """收藏记录的编号带图源前缀，准入登记要用原始编号。"""
    source = str(item.get("source") or "")
    ident = str(item.get("id") or "")
    prefix = f"{source}:"
    payload = dict(item)
    if source and ident.startswith(prefix):
        payload["id"] = ident[len(prefix):]
    from src.core import policy
    policy.register(payload, allow_nsfw=adult_allowed())
    return payload


def ensure_local(item: dict[str, Any]) -> dict[str, Any]:
    attached = _attach_local(item)
    if attached.get("downloaded"):
        return attached
    if not approved(item, allow_nsfw=adult_allowed()):
        raise ValueError("收藏的图片已不能下载")
    record = download_one(item, str(item.get("category") or "收藏"))
    with _lock:
        data = _read()
        for old in data["items"]:
            if old.get("id") == item.get("id"):
                old["path"] = record.get("path") or ""
                old["width"] = record.get("width") or old.get("width") or 0
                old["height"] = record.get("height") or old.get("height") or 0
        _write(data)
    return _attach_local({**item, "path": record.get("path") or ""})
