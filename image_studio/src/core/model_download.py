"""Lazy model downloader used by packaged Image Studio tasks."""

from __future__ import annotations

import urllib.request
from pathlib import Path
from typing import Callable

from src.core.errors import CancelledError
from src.core.models import (
    DEFAULT_FACE_RESTORER,
    DETECTOR_FILENAME,
    DETECTOR_URLS,
    FACE_RESTORERS,
    MODELS,
    detector_path,
    face_restorer_path,
    model_path,
    writable_models_dir,
)

StatusCallback = Callable[[str], None]
StopCallback = Callable[[], bool]


def _ready(path: Path, min_size: int) -> bool:
    return path.is_file() and path.stat().st_size > min_size


def _download(url: str, dest: Path, on_status: StatusCallback, should_stop: StopCallback | None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    on_status(f"下载模型: {dest.name}")
    req = urllib.request.Request(url, headers={"User-Agent": "ImageStudio/1.0"})
    with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as f:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        last_pct = -1
        while True:
            if should_stop and should_stop():
                raise CancelledError("已取消")
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                pct = int(done * 100 / total)
                if pct >= last_pct + 10 or pct == 100:
                    last_pct = pct
                    on_status(f"下载模型 {dest.name}: {pct}%")
    tmp.replace(dest)


def ensure_upscale_models(
    model_id: str,
    face_restore: bool,
    face_restorer: str,
    on_status: StatusCallback | None = None,
    should_stop: StopCallback | None = None,
) -> None:
    """Download missing models required by the selected AI task."""
    notify = on_status or (lambda _msg: None)
    target_dir = writable_models_dir()
    notify(f"模型目录: {target_dir}")

    assets: list[tuple[str, str, str, tuple[str, ...], int, Path]] = []
    spec = MODELS.get(model_id) or MODELS[next(iter(MODELS))]
    assets.append((spec.id, spec.name, spec.filename, spec.urls, 1_000_000, model_path(spec.id)))

    if face_restore:
        assets.append(("yunet", "YuNet 人脸检测", DETECTOR_FILENAME, DETECTOR_URLS, 100_000, detector_path()))
        restorer_id = face_restorer if face_restorer in FACE_RESTORERS else DEFAULT_FACE_RESTORER
        restorer = FACE_RESTORERS[restorer_id]
        assets.append(
            (
                restorer.id,
                restorer.name,
                restorer.filename,
                restorer.urls,
                1_000_000,
                face_restorer_path(restorer.id),
            )
        )

    for asset_id, name, filename, urls, min_size, current_path in assets:
        if should_stop and should_stop():
            raise CancelledError("已取消")
        if _ready(current_path, min_size):
            notify(f"模型已就绪: {filename}")
            continue

        dest = target_dir / filename
        if _ready(dest, min_size):
            notify(f"模型已就绪: {filename}")
            continue

        notify(f"缺少模型: {name}，开始自动下载")
        last_error: Exception | None = None
        for url in urls:
            try:
                _download(url, dest, notify, should_stop)
                if _ready(dest, min_size):
                    notify(f"模型下载完成: {filename}")
                    last_error = None
                    break
            except CancelledError:
                raise
            except Exception as exc:
                last_error = exc
                notify(f"模型下载失败，尝试备用源: {asset_id}")
        if last_error is not None and not _ready(dest, min_size):
            raise RuntimeError(f"无法下载模型 {filename}: {last_error}") from last_error
