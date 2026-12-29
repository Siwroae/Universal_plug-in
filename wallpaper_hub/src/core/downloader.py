"""后台异步下载队列，避免阻塞浏览和搜索。"""

from __future__ import annotations

import threading
from collections import deque
from typing import Any

from src.core.library import download_one, record_key

_WORKER_COUNT = 3
_cv = threading.Condition()
_Job = tuple[dict[str, Any], str]
_queue: deque[_Job] = deque()
_failed: list[_Job] = []
_seen: set[str] = set()
_workers: list[threading.Thread] = []
_inflight = 0
_current = ""
_session: dict[str, Any] = {
    "busy": False,
    "total": 0,
    "done": 0,
    "failed": 0,
    "errors": [],
    "finish_id": 0,
}


def enqueue(items: list[dict[str, Any]], category_name: str) -> dict[str, Any]:
    with _cv:
        return _submit([(item.copy(), category_name) for item in items])


def retry_failed() -> dict[str, Any]:
    """仅重试刚结束批次的失败项；运行中重复点击不产生新任务。"""
    with _cv:
        if _session["busy"] or not _failed:
            return status()
        return _submit(_failed.copy())


def _submit(jobs: list[_Job]) -> dict[str, Any]:
    # 调用者持有 _cv。先校验整批，再修改队列，避免异常导致部分任务滞留。
    unique = {record_key(item): (item, category) for item, category in jobs}
    if not unique:
        return status()
    if not _session["busy"]:
        _session.update(total=0, done=0, failed=0, errors=[], busy=True)
        _failed.clear()
        _seen.clear()
    for key, job in unique.items():
        if key not in _seen:
            _seen.add(key)
            _queue.append(job)
            _session["total"] += 1
    _ensure_workers()
    _cv.notify_all()
    return status()


def status() -> dict[str, Any]:
    with _cv:
        return {
            "busy": bool(_session["busy"]),
            "queued": len(_queue) + _inflight,
            "total": int(_session["total"]),
            "done": int(_session["done"]),
            "failed": int(_session["failed"]),
            "current": _current,
            "finish_id": int(_session["finish_id"]),
            "errors": list(_session["errors"]),
        }


def _ensure_workers() -> None:
    global _workers
    _workers = [t for t in _workers if t.is_alive()]
    while len(_workers) < _WORKER_COUNT:
        worker = threading.Thread(
            target=_run,
            name=f"wallpaper-downloader-{len(_workers)}",
            daemon=True,
        )
        worker.start()
        _workers.append(worker)


def _run() -> None:
    global _current, _inflight
    while True:
        with _cv:
            while not _queue:
                _cv.wait()
            item, category_name = _queue.popleft()
            _inflight += 1
            _current = str(item.get("title") or item.get("id") or "下载中")
        error = ""
        try:
            download_one(item, category_name)
        except Exception as exc:
            error = f"{item['source']}:{item['id']}: {str(exc) or type(exc).__name__}"
        with _cv:
            if not error:
                _session["done"] += 1
            else:
                _session["failed"] += 1
                _failed.append((item, category_name))
                _session["errors"].append(error[:240])
            _inflight = max(0, _inflight - 1)
            if not _queue and _inflight == 0:
                _current = ""
                if _session["busy"]:
                    _session["busy"] = False
                    _session["finish_id"] = int(_session["finish_id"]) + 1
            _cv.notify_all()
