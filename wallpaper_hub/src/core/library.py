"""本地图库。仅发布校验完成的图片，索引的读改写在同一把锁内完成。"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from PIL import Image

from src.core import health
from src.core.config import data_roots, library_path, load_config
from src.providers.base import USER_AGENT, configured_proxy, host_allowed, http_client

_lib_lock = threading.RLock()
# 同一作品跨分类只下载一次，不占用索引锁等待网络。
_download_locks = [threading.Lock() for _ in range(64)]
_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "BMP": ".bmp"}
_EXTENSIONS = set(_FORMATS.values()) | {".jpeg"}
_CREDITS = ("author", "license", "license_url", "attribution", "page_url")


def _safe_name(text: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text).strip()[:80].rstrip(". ")
    return cleaned or "untitled"


@contextmanager
def _temporary_file(folder: Path) -> Iterator[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".part", delete=False) as fh:
        path = Path(fh.name)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


def _atomic_json(path: Path, data: Any) -> None:
    with _temporary_file(path.parent) as temp:
        with temp.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temp, path)


def _read_index(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not all(
        isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"]
        and isinstance(row.get("path", ""), str)
        for row in data
    ):
        raise ValueError("图库索引格式错误")
    return data


def _existing_index() -> list[dict[str, Any]] | None:
    path = library_path()
    for candidate in (path, path.with_suffix(".json.bak")):
        try:
            items = _read_index(candidate)
        except FileNotFoundError:
            continue
        except (ValueError, RecursionError):
            # 保留损坏的原件供手动恢复；权限等 I/O 错误不能被当成空库。
            candidate.rename(candidate.with_name(f"{candidate.name}.{time.time_ns()}.corrupt"))
            continue
        if candidate != path:
            _atomic_json(path, items)
        return items
    return None


def refresh_library_sizes(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """卡片按记录宽高排版。文件实际尺寸变了时，先改成真实比例，避免整图被裁进错误的框。"""
    changed = False
    for row in items:
        path = Path(str(row.get("path") or ""))
        if not path.is_file():
            continue
        try:
            with Image.open(path) as image:
                width, height = image.size
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            continue
        if width > 0 and height > 0 and (row.get("width") != width or row.get("height") != height):
            row["width"] = width
            row["height"] = height
            changed = True
    if changed:
        save_library(items)
    return items


def load_library() -> list[dict[str, Any]]:
    with _lib_lock:
        items = _existing_index()
        if items is not None:
            return items
        # 索引和备份均不可用时，仅从已有文件建档，不视为可删除的托管文件。
        items = []
        _scan_folder(_download_root(), items)
        save_library(items)
        return items


def save_library(items: list[dict[str, Any]]) -> None:
    with _lib_lock:
        path = library_path()
        _atomic_json(path, items)
        # 备份也保存最新一次提交，包括最后一张图片、收藏和删除操作。
        try:
            _atomic_json(path.with_suffix(".json.bak"), items)
        except OSError:
            # 主索引已提交；保留上一份完整备份，不能把已提交的下载当作失败回滚。
            logging.exception("图库备份写入失败")


def _download_root() -> Path:
    return Path(load_config()["download_dir"]).resolve()


def classify_folder(category_name: str) -> Path:
    root = _download_root()
    folder = (root / _safe_name(category_name or "未分类")).resolve()
    if root not in folder.parents:
        raise ValueError("分类目录超出下载目录")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _image_info(path: Path) -> tuple[int, int, str]:
    try:
        with Image.open(path, formats=list(_FORMATS)) as image:
            ext = _FORMATS[image.format]
            image.verify()
        if ext == ".png":
            # Pillow 在读到 IEND 时就停止 verify，末尾 CRC 被截断也可能通过。
            with path.open("rb") as fh:
                fh.seek(-12, os.SEEK_END)
                if fh.read() != b"\x00\x00\x00\x00IEND\xaeB`\x82":
                    raise ValueError("PNG 结束块不完整")
        # verify 对 JPEG 等格式不解码像素，必须重新打开并完整解码。
        with Image.open(path, formats=list(_FORMATS)) as image:
            image.load()
            return image.width, image.height, ext
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("图片损坏、不完整或格式不支持") from exc


def _publish(temp: Path, dest: Path) -> Path:
    """同目录原子发布；重名时保留原文件，包含未被索引的用户文件。"""
    candidate = dest
    suffix = 1
    while True:
        try:
            if os.name == "nt":
                os.rename(temp, candidate)  # Windows 的 rename 不覆盖已有目标
            else:
                os.link(temp, candidate)
            return candidate
        except FileExistsError:
            suffix += 1
            candidate = dest.with_name(f"{dest.stem}_{suffix}{dest.suffix}")


def record_key(item: dict[str, Any]) -> str:
    source = str(item.get("source") or "").strip()
    origin = str(item.get("origin") or source).strip().lower()
    raw_id = str(item.get("origin_id") or item.get("original_id") or item.get("id") or "").strip()
    raw_id = raw_id.removeprefix(f"{source}:").removeprefix(f"{origin}:")
    if not source or not origin or not raw_id:
        raise ValueError("缺少图片来源或 ID")
    return f"{origin}:{raw_id}"


def _cached_record(key: str, item: dict[str, Any]) -> dict[str, Any] | None:
    with _lib_lock:
        items = load_library()
        old = next((row for row in items if row["id"] == key), None)
        if not old or not old.get("path"):
            return None
        try:
            width, height, _ = _image_info(Path(old["path"]))
        except ValueError:
            return None
        updated = {**old, "width": width, "height": height}
        for field in (*_CREDITS, "origin"):
            if item.get(field) and not updated.get(field):
                updated[field] = item[field]
        if updated != old:
            old.update(updated)
            save_library(items)
        return old


def download_one(item: dict[str, Any], category_name: str) -> dict[str, Any]:
    url = str(item.get("url") or "")
    if not url or not host_allowed(url):
        raise ValueError("图片地址不在允许的图源范围内")

    key = record_key(item)
    with _download_locks[hash(key) % len(_download_locks)]:
        cached = _cached_record(key, item)
        if cached is not None:
            return cached

        folder = classify_folder(category_name)
        with _temporary_file(folder) as temp:
            start = time.monotonic()
            error = "图片下载或校验失败"
            try:
                width, height, ext = _fetch_image(item, temp)
                error = "图片或图库索引写入失败"
                with _lib_lock:
                    dest = _publish(temp, folder / (_safe_name(key.replace(":", "_", 1)) + ext))
                    try:
                        record = _make_record(item, category_name, dest)
                        record.update(width=width, height=height)
                        _upsert(record)
                    except Exception:
                        dest.unlink(missing_ok=True)
                        raise
                error = ""
                return record
            finally:
                # 缓存命中不计入图源健康度；代理回退也只记一次最终结果。
                elapsed_ms = (time.monotonic() - start) * 1000
                health.record(str(item["source"]), "download", elapsed_ms, error=error)


def _fetch_image(item: dict[str, Any], temp: Path) -> tuple[int, int, str]:
    referer = {
        "wallhaven": "https://wallhaven.cc/",
        "360": "https://www.360.cn/",
        "beauty": "https://wallhaven.cc/",
        "bing": "https://www.bing.com/",
        "openverse": "https://openverse.org/",
        "artic": "https://www.artic.edu/",
        "cleveland": "https://www.clevelandart.org/",
        "flickr": "https://www.flickr.com/",
        "wikimedia": "https://commons.wikimedia.org/",
        "reddit": "https://www.reddit.com/",
        "nasa": "https://images.nasa.gov/",
        "safebooru": "https://safebooru.org/",
        "konachan": "https://konachan.com/",
        "zerochan": "https://www.zerochan.net/",
        "animepictures": "https://anime-pictures.net/",
        "peapix": "https://peapix.com/",
        "met": "https://www.metmuseum.org/",
        "picsum": "https://picsum.photos/",
    }.get(str(item.get("source") or ""), "")

    from src.providers.wallhaven import auth_headers

    headers = auth_headers(str(item.get("url") or ""), {"User-Agent": USER_AGENT})
    if referer:
        headers["Referer"] = referer

    # 先按配置代理下载，失败再直连。连接超时或中断时整轮再试两次。
    attempts: list[bool] = [True, False] if configured_proxy() else [False]
    last_exc: Exception | None = None
    for round_no in range(3):
        for use_proxy in attempts:
            try:
                _download_stream(item["url"], headers, temp, use_proxy=use_proxy)
                return _image_info(temp)
            except Exception as exc:
                last_exc = exc
                if use_proxy:
                    continue
        if round_no == 2 or not _transient_download_error(last_exc):
            break
        time.sleep(0.6 * (round_no + 1))
    raise RuntimeError(f"下载失败: {last_exc}") from last_exc


def _transient_download_error(exc: Exception | None) -> bool:
    text = str(exc or "").lower()
    return any(word in text for word in ("timeout", "timed out", "connect", "connection", "proxy", "temporarily", "reset"))


def _download_stream(
    url: str,
    headers: dict[str, str],
    dest: Path,
    *,
    use_proxy: bool,
) -> None:
    with http_client(timeout=60.0, proxy=True if use_proxy else None, connect=20) as client:
        with client.stream("GET", url, headers=headers) as resp:
            resp.raise_for_status()
            if resp.status_code != 200 or "content-range" in resp.headers:
                raise ValueError("服务器未返回完整图片")
            length = resp.headers.get("content-length")
            with dest.open("wb") as fh:
                for chunk in resp.iter_bytes(64 * 1024):
                    fh.write(chunk)
                if length and not resp.headers.get("content-encoding") and fh.tell() != int(length):
                    raise ValueError("下载长度与服务器声明不符")
                fh.flush()
                os.fsync(fh.fileno())


def apply_desktop_wallpaper(path: str) -> None:
    from src.core import rotation

    rotation.apply(path)


def download_and_set(item: dict[str, Any], category_name: str) -> dict[str, Any]:
    record = download_one(item, category_name)
    apply_desktop_wallpaper(str(record["path"]))
    return record


def _make_record(item: dict[str, Any], category_name: str, dest: Path) -> dict[str, Any]:
    return {
        "id": record_key(item),
        "source": item.get("source"),
        "origin": item.get("origin") or item.get("source"),
        "title": item.get("title"),
        "category": category_name,
        "path": str(dest),
        "url": item.get("url"),
        **{key: item.get(key) or "" for key in _CREDITS},
        "width": item.get("width") or 0,
        "height": item.get("height") or 0,
        "favorite": False,
        "managed": True,
        "saved_at": int(time.time()),
    }


def _upsert(record: dict[str, Any]) -> None:
    with _lib_lock:
        items = load_library()
        for old in items:
            if old["id"] == record["id"]:
                record["favorite"] = bool(old.get("favorite"))
                for field in _CREDITS:
                    if not record.get(field) and old.get(field):
                        record[field] = old[field]
        items = [x for x in items if x.get("id") != record["id"]]
        items.insert(0, record)
        save_library(items)


def set_favorite(record_id: str, favorite: bool) -> dict[str, Any]:
    with _lib_lock:
        items = load_library()
        for item in items:
            if item["id"] == record_id:
                item["favorite"] = bool(favorite)
                save_library(items)
                return item
        raise ValueError("图库记录不存在")


def delete_record(record_id: str, remove_file: bool = False) -> None:
    with _lib_lock:
        items = load_library()
        keep = [row for row in items if row["id"] != record_id]
        if len(keep) == len(items):
            return
        if remove_file:
            # 保存目录改过之后，旧文件可能还在程序数据目录里，不能只认当前下载目录。
            roots = []
            for folder in (_download_root(), library_path().parent, *data_roots()):
                try:
                    roots.append(folder.resolve())
                except OSError:
                    continue
            shared = {Path(row["path"]).resolve() for row in keep if row.get("path")}
            for row in items:
                if (row["id"] != record_id or row.get("managed") is not True
                        or row.get("source") == "local" or not row.get("path")):
                    continue
                target = Path(row["path"])
                real = target.resolve()
                inside = any(root == real or root in real.parents for root in roots)
                if inside and real not in shared and not target.is_symlink():
                    target.unlink(missing_ok=True)
        save_library(keep)


def _scan_folder(folder: Path, items: list[dict[str, Any]]) -> dict[str, Any]:
    known = {Path(row["path"]).resolve() for row in items if row.get("path")}
    ids = {row["id"] for row in items}
    added: list[dict[str, Any]] = []
    skipped = 0
    errors: list[str] = []
    for path in folder.rglob("*"):
        if path.suffix.lower() not in _EXTENSIONS:
            continue
        try:
            if not path.is_file() or path.is_symlink():
                skipped += 1
                continue
            path = path.resolve()
            digest = hashlib.sha256(os.path.normcase(str(path)).encode()).hexdigest()
            if folder not in path.parents or path in known or f"local:{digest}" in ids:
                skipped += 1
                continue
            width, height, _ = _image_info(path)
            record = _make_record(
                {"source": "local", "id": digest, "title": path.stem, "width": width, "height": height},
                path.parent.name or "本地导入",
                path,
            )
            record["managed"] = False
            added.append(record)
            known.add(path)
            ids.add(record["id"])
        except (OSError, ValueError) as exc:
            errors.append(f"{path.name}: {exc}")
    items[:0] = added
    return {"imported": len(added), "skipped": skipped, "failed": len(errors),
            "errors": errors, "total": len(items)}


def import_folder(path: str) -> dict[str, Any]:
    folder = Path(path).expanduser().resolve()
    if not path.strip() or not folder.is_dir():
        raise ValueError("请选择存在的文件夹")
    with _lib_lock:
        items = _existing_index()
        rebuild = items is None
        if items is None:
            items = []
        result = _scan_folder(folder, items)
        if rebuild:
            root = _download_root()
            if folder != root and folder not in root.parents:
                _scan_folder(root, items)
                result["total"] = len(items)
        if rebuild or result["imported"]:
            save_library(items)
        return result


def rebuild_library() -> dict[str, Any]:
    """仅补录下载目录内未索引的图片，不重写原有分类、授权信息或收藏。"""
    return import_folder(str(_download_root()))
