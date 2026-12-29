"""Real-ESRGAN ONNX upscaler with tiled inference."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

import numpy as np
from PIL import Image

from src.core.errors import CancelledError
from src.core.models import DEFAULT_MODEL_ID, get_spec, model_path

TileProgressCallback = Callable[[int, int], None]
StopCallback = Callable[[], bool]

_session_lock = threading.Lock()
_sessions: dict[str, object] = {}


def _providers() -> list[str]:
    try:
        import onnxruntime as ort

        available = set(ort.get_available_providers())
    except Exception:
        return ["CPUExecutionProvider"]
    preferred = ["DmlExecutionProvider", "CUDAExecutionProvider", "CPUExecutionProvider"]
    return [p for p in preferred if p in available] or ["CPUExecutionProvider"]


def get_session(model_id: str = DEFAULT_MODEL_ID):
    import onnxruntime as ort

    path = model_path(model_id)
    if not path.is_file():
        raise FileNotFoundError(
            f"模型未找到: {path}\n请先运行 scripts\\download_models.py 下载模型。"
        )
    key = str(path.resolve())
    with _session_lock:
        sess = _sessions.get(key)
        if sess is not None:
            return sess
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        sess = ort.InferenceSession(str(path), sess_options=so, providers=_providers())
        _sessions[key] = sess
        return sess


def _infer_tile_size(session, fallback: int) -> int:
    shape = session.get_inputs()[0].shape
    if len(shape) >= 4:
        h, w = shape[2], shape[3]
        if isinstance(h, int) and isinstance(w, int) and h > 0 and w > 0:
            return int(h)
    return max(64, fallback)


def _to_nchw(img: Image.Image) -> np.ndarray:
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    return np.transpose(rgb, (2, 0, 1))[np.newaxis, ...]


def _from_nchw(arr: np.ndarray) -> np.ndarray:
    """Return HxWx3 uint8."""
    x = np.clip(arr[0], 0.0, 1.0)
    x = np.transpose(x, (1, 2, 0))
    return (x * 255.0 + 0.5).astype(np.uint8)


def _run_tile(session, tile_rgb: np.ndarray, tile_size: int) -> np.ndarray:
    """tile_rgb: HxWx3 uint8, may be smaller than tile_size. Returns upscaled HxWx3."""
    h, w = tile_rgb.shape[:2]
    if h != tile_size or w != tile_size:
        canvas = np.zeros((tile_size, tile_size, 3), dtype=np.uint8)
        canvas[:h, :w] = tile_rgb
        work = canvas
    else:
        work = tile_rgb

    inp = _to_nchw(Image.fromarray(work, mode="RGB"))
    input_name = session.get_inputs()[0].name
    out = session.run(None, {input_name: inp})[0]
    result = _from_nchw(out)

    if h != tile_size or w != tile_size:
        scale_y = result.shape[0] / tile_size
        scale_x = result.shape[1] / tile_size
        result = result[: int(round(h * scale_y)), : int(round(w * scale_x))]
    return result


def _resolve_tile_workers(session, requested: int | None) -> int:
    if requested and requested > 0:
        return max(1, min(4, int(requested)))
    providers = set(session.get_providers())
    gpu_like = {"DmlExecutionProvider", "CUDAExecutionProvider", "CoreMLExecutionProvider"}
    # GPU providers usually serialize or compete for VRAM; CPU benefits more from modest parallelism.
    return 1 if providers & gpu_like else 2


def _raised_cosine_ramp(n: int) -> np.ndarray:
    """0→1 raised-cosine weights for the first n samples."""
    t = (np.arange(n, dtype=np.float32) + 1.0) / float(n + 1)
    return 0.5 - 0.5 * np.cos(np.pi * t)


def _edge_weights(length: int, fade: int) -> np.ndarray:
    weights = np.ones(length, dtype=np.float32)
    if fade <= 0 or length <= 1:
        return weights
    n = min(fade, max(1, length // 2))
    ramp = _raised_cosine_ramp(n)
    weights[:n] *= ramp
    weights[-n:] *= ramp[::-1]
    return weights


def _blend_tile(
    acc: np.ndarray,
    weight: np.ndarray,
    up: np.ndarray,
    y: int,
    x: int,
    model_scale: int,
    ov: int,
) -> None:
    oy, ox = y * model_scale, x * model_scale
    oh, ow = up.shape[:2]
    fade = max(1, ov * model_scale)
    mask = _edge_weights(oh, fade)[:, None] * _edge_weights(ow, fade)[None, :]
    acc[oy : oy + oh, ox : ox + ow] += up.astype(np.float32) * mask[..., None]
    weight[oy : oy + oh, ox : ox + ow] += mask


def upscale_image(
    image: Image.Image,
    model_id: str = DEFAULT_MODEL_ID,
    out_scale: int = 4,
    tile_size: int | None = None,
    overlap: int = 24,
    tile_workers: int | None = None,
    on_tile_progress: TileProgressCallback | None = None,
    should_stop: StopCallback | None = None,
) -> Image.Image:
    """Upscale RGB image. out_scale may be 2 or 4; clamped to the model scale."""
    spec = get_spec(model_id)
    session = get_session(model_id)
    model_scale = spec.scale
    out_scale = min(int(out_scale), model_scale) if out_scale > 0 else model_scale
    ts = tile_size or _infer_tile_size(session, spec.tile or 128)
    ov = max(0, min(overlap, max(8, ts // 3)))

    src = np.asarray(image.convert("RGB"), dtype=np.uint8)
    sh, sw = src.shape[:2]

    dh, dw = sh * model_scale, sw * model_scale
    acc = np.zeros((dh, dw, 3), dtype=np.float32)
    weight = np.zeros((dh, dw), dtype=np.float32)

    step = max(1, ts - ov)
    ys = list(range(0, max(1, sh - ts + 1), step))
    xs = list(range(0, max(1, sw - ts + 1), step))
    if not ys:
        ys = [0]
    if not xs:
        xs = [0]
    last_y = max(0, sh - ts)
    last_x = max(0, sw - ts)
    if ys[-1] != last_y:
        ys.append(last_y)
    if xs[-1] != last_x:
        xs.append(last_x)
    ys = sorted(set(ys))
    xs = sorted(set(xs))

    coords = [(y, x) for y in ys for x in xs]
    tile_total = len(coords)
    workers = min(_resolve_tile_workers(session, tile_workers), tile_total)
    if on_tile_progress:
        on_tile_progress(0, tile_total)

    def run_one(y: int, x: int) -> tuple[int, int, np.ndarray]:
        if should_stop and should_stop():
            raise CancelledError("已取消")
        y1 = min(y + ts, sh)
        x1 = min(x + ts, sw)
        tile = src[y:y1, x:x1]
        return y, x, _run_tile(session, tile, ts)

    if workers <= 1:
        for i, (y, x) in enumerate(coords, start=1):
            y, x, up = run_one(y, x)
            _blend_tile(acc, weight, up, y, x, model_scale, ov)
            if on_tile_progress:
                on_tile_progress(i, tile_total)
    else:
        done = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(run_one, y, x) for y, x in coords]
            try:
                for fut in as_completed(futures):
                    if should_stop and should_stop():
                        for pending in futures:
                            pending.cancel()
                        raise CancelledError("已取消")
                    y, x, up = fut.result()
                    _blend_tile(acc, weight, up, y, x, model_scale, ov)
                    done += 1
                    if on_tile_progress:
                        on_tile_progress(done, tile_total)
            except Exception:
                for pending in futures:
                    pending.cancel()
                raise

    weight = np.maximum(weight, 1e-6)
    out = (acc / weight[..., None]).clip(0, 255).astype(np.uint8)
    canvas = Image.fromarray(out, mode="RGB")

    if out_scale == model_scale:
        return canvas
    if 0 < out_scale < model_scale:
        tw = max(1, int(round(sw * out_scale)))
        th = max(1, int(round(sh * out_scale)))
        return canvas.resize((tw, th), Image.Resampling.LANCZOS)
    return canvas


def warmup(model_id: str = DEFAULT_MODEL_ID) -> dict:
    session = get_session(model_id)
    return {
        "model_id": model_id,
        "path": str(model_path(model_id)),
        "providers": session.get_providers(),
        "tile": _infer_tile_size(session, get_spec(model_id).tile or 128),
    }
