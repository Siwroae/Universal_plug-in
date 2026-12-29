"""仅在本次运行内统计真实请求，不保存搜索词、图片地址或本地路径。"""

import time
from threading import Lock

from src.core.policy import SOURCES

_lock = Lock()
_stats: dict[tuple[str, str], dict] = {}
_pause: dict[str, float] = {}


def record(source: str, stage: str, elapsed_ms: float, error: str = "") -> None:
    if source not in SOURCES:
        return
    with _lock:
        line = _stats.setdefault((source, stage), {
            "count": 0, "success": 0, "total_ms": 0, "streak": 0,
        })
        line["count"] += 1
        line["total_ms"] += max(0, int(elapsed_ms))
        line["success"] += int(not error)
        line["streak"] = line["streak"] + 1 if error else 0
        line["last_error"] = error[:60]
        if stage == "search":
            if not error:
                _pause.pop(source, None)
            elif "限流" in error or line["streak"] >= 3:
                _pause[source] = time.monotonic() + min(600, 60 * max(1, line["streak"] - 2))


def cooldown(source: str) -> int:
    with _lock:
        return max(0, round(_pause.get(source, 0) - time.monotonic()))


def snapshot() -> list[dict]:
    with _lock:
        return [
            {"source": source, "stage": stage, "count": d["count"], "success": d["success"],
             "avg_ms": round(d["total_ms"] / d["count"]), "error": d["last_error"]}
            for (source, stage), d in sorted(_stats.items())
        ]
