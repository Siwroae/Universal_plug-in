"""Face-aware restoration using YuNet + CodeFormer/GFPGAN ONNX."""

from __future__ import annotations

import threading
from typing import Callable

import cv2
import numpy as np
from PIL import Image

from src.core.errors import CancelledError
from src.core.models import (
    DEFAULT_FACE_RESTORER,
    detector_path,
    face_restorer_path,
    get_face_restorer_spec,
)
from src.core.upscale import _providers

StopCallback = Callable[[], bool]

FACE_SIZE = 512

# FFHQ five-point alignment template (image-left eye, image-right eye, ...).
_FACE_TEMPLATE = np.array(
    [
        [192.98138, 239.94708],
        [318.90277, 240.19360],
        [256.63416, 314.01935],
        [201.26117, 371.41043],
        [313.08905, 371.15118],
    ],
    dtype=np.float32,
)

_sessions: dict[str, object] = {}
_session_lock = threading.Lock()
_face_mask_cache: np.ndarray | None = None
_eye_band_cache: np.ndarray | None = None


def _get_session(restorer_id: str):
    path = face_restorer_path(restorer_id)
    if not path.is_file():
        raise FileNotFoundError(f"人脸修复模型未找到: {path}")

    key = str(path.resolve())
    with _session_lock:
        sess = _sessions.get(key)
        if sess is not None:
            return sess

        import onnxruntime as ort

        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        sess = ort.InferenceSession(str(path), sess_options=options, providers=_providers())
        _sessions[key] = sess
        return sess


def _detect_landmarks(rgb: np.ndarray, max_side: int = 1600) -> list[np.ndarray]:
    model = detector_path()
    if not model.is_file():
        raise FileNotFoundError(f"人脸检测模型未找到: {model}")

    height, width = rgb.shape[:2]
    detect_scale = min(1.0, max_side / max(width, height))
    if detect_scale < 1:
        detect = cv2.resize(
            rgb,
            (max(1, round(width * detect_scale)), max(1, round(height * detect_scale))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        detect = rgb

    dh, dw = detect.shape[:2]
    detector = cv2.FaceDetectorYN.create(
        str(model),
        "",
        (dw, dh),
        0.7,
        0.3,
        5000,
    )
    _, faces = detector.detect(cv2.cvtColor(detect, cv2.COLOR_RGB2BGR))
    if faces is None:
        return []

    results: list[np.ndarray] = []
    inv_scale = 1.0 / detect_scale
    for face in faces:
        box_w, box_h = float(face[2]), float(face[3])
        if min(box_w, box_h) < 24:
            continue
        points = face[4:14].reshape(5, 2).astype(np.float32) * inv_scale
        results.append(points)
    return results


def _interocular(points: np.ndarray) -> float:
    return float(np.linalg.norm(points[0] - points[1]))


def _to_model_input(face_rgb: np.ndarray) -> np.ndarray:
    tensor = face_rgb.astype(np.float32) / 127.5 - 1.0
    return np.transpose(tensor, (2, 0, 1))[None, ...]


def _from_model_output(arr: np.ndarray) -> np.ndarray:
    x = np.transpose(arr[0], (1, 2, 0))
    return np.clip((x + 1.0) * 127.5, 0, 255).astype(np.uint8)


def _restore_gfpgan(face_rgb: np.ndarray) -> np.ndarray:
    session = _get_session("gfpgan")
    name = session.get_inputs()[0].name
    out = session.run(None, {name: _to_model_input(face_rgb)})[0]
    return _from_model_output(out)


def _restore_codeformer(face_rgb: np.ndarray, fidelity: float) -> np.ndarray:
    session = _get_session("codeformer")
    fidelity = max(0.0, min(1.0, float(fidelity)))
    feeds: dict[str, np.ndarray] = {}
    for inp in session.get_inputs():
        name = inp.name
        shape = list(inp.shape or [])
        if len(shape) == 4:
            feeds[name] = _to_model_input(face_rgb)
            continue
        dtype = (
            np.float64
            if "float64" in str(inp.type).lower() or "double" in str(inp.type).lower()
            else np.float32
        )
        if len(shape) == 0:
            feeds[name] = np.array(fidelity, dtype=dtype)
        else:
            feeds[name] = np.array([fidelity], dtype=dtype)
    out = session.run(None, feeds)[0]
    return _from_model_output(out)


def _restore_aligned(
    face_rgb: np.ndarray,
    restorer_id: str,
    fidelity: float,
) -> np.ndarray:
    if restorer_id == "codeformer":
        return _restore_codeformer(face_rgb, fidelity)
    return _restore_gfpgan(face_rgb)


def _face_mask() -> np.ndarray:
    global _face_mask_cache
    if _face_mask_cache is not None:
        return _face_mask_cache
    mask = np.zeros((FACE_SIZE, FACE_SIZE), dtype=np.float32)
    cv2.ellipse(mask, (FACE_SIZE // 2, 286), (176, 218), 0, 0, 360, 1.0, -1)
    mask[:82, :] = 0
    _face_mask_cache = cv2.GaussianBlur(mask, (0, 0), 18)
    return _face_mask_cache


def _eye_band() -> np.ndarray:
    """Soft mask over eyes + winged eyeliner region in aligned 512 space."""
    global _eye_band_cache
    if _eye_band_cache is not None:
        return _eye_band_cache
    band = np.zeros((FACE_SIZE, FACE_SIZE), dtype=np.float32)
    # Broad eye strip covering both eyes and cat-eye wings.
    cv2.ellipse(band, (256, 232), (155, 58), 0, 0, 360, 1.0, -1)
    cv2.ellipse(band, (168, 230), (62, 42), -18, 0, 360, 1.0, -1)
    cv2.ellipse(band, (344, 230), (62, 42), 18, 0, 360, 1.0, -1)
    # Slightly stronger core on pupils.
    for x, y in _FACE_TEMPLATE[:2]:
        cv2.circle(band, (int(round(x)), int(round(y))), 28, 1.0, -1)
    _eye_band_cache = cv2.GaussianBlur(band, (0, 0), 10)
    return _eye_band_cache


def _resolve_restorer(restorer: str) -> str:
    restorer_id = restorer if restorer in ("codeformer", "gfpgan") else DEFAULT_FACE_RESTORER
    try:
        get_face_restorer_spec(restorer_id)
        if not face_restorer_path(restorer_id).is_file():
            raise FileNotFoundError(restorer_id)
        return restorer_id
    except Exception:
        alt = "gfpgan" if restorer_id == "codeformer" else "codeformer"
        if face_restorer_path(alt).is_file():
            return alt
        raise FileNotFoundError("未找到可用的人脸修复模型（CodeFormer / GFPGAN）") from None


def restore_faces(
    image: Image.Image,
    strength: float = 0.4,
    fidelity: float = 0.85,
    restorer: str = DEFAULT_FACE_RESTORER,
    eye_protect: float = 0.92,
    max_faces: int = 8,
    min_interocular: float = 36.0,
    should_stop: StopCallback | None = None,
) -> tuple[Image.Image, int]:
    """Restore detected faces and softly blend them back.

    Tiny faces are skipped: warping a ~20px face to 512px then running
    CodeFormer invents a different identity (common AI-preview failure).

    Eyes/eyeliner keep mostly the pre-restore (Real-ESRGAN) pixels.
    """
    strength = max(0.0, min(1.0, float(strength)))
    if strength <= 0:
        return image.convert("RGB"), 0

    restorer_id = _resolve_restorer(restorer)
    eye_protect = max(0.0, min(0.98, float(eye_protect)))
    fidelity = max(0.0, min(1.0, float(fidelity)))

    if should_stop and should_stop():
        raise CancelledError("已取消")

    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    landmarks = _detect_landmarks(rgb)
    if not landmarks:
        return image.convert("RGB"), 0

    output = rgb.astype(np.float32)
    base_mask = _face_mask()
    eye_band = _eye_band()
    # Restoration multiplier: ~0 inside eyes when protect is high.
    restore_weight = 1.0 - eye_protect * eye_band
    restored_count = 0

    for points in landmarks[:max_faces]:
        if should_stop and should_stop():
            raise CancelledError("已取消")

        # Skip faces that lack enough source pixels — prevents "face collapse".
        if _interocular(points) < min_interocular:
            continue

        matrix, _ = cv2.estimateAffinePartial2D(
            points,
            _FACE_TEMPLATE,
            method=cv2.LMEDS,
        )
        if matrix is None:
            continue

        aligned = cv2.warpAffine(
            rgb,
            matrix,
            (FACE_SIZE, FACE_SIZE),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REFLECT_101,
        )
        restored = _restore_aligned(aligned, restorer_id, fidelity)

        local = (strength * restore_weight)[..., None]
        blended = aligned.astype(np.float32) * (1.0 - local) + restored.astype(np.float32) * local

        # Hard keep: force original eye/eyeliner pixels back on top.
        keep = (eye_protect * eye_band)[..., None]
        blended = blended * (1.0 - keep) + aligned.astype(np.float32) * keep

        inverse = cv2.invertAffineTransform(matrix)
        height, width = rgb.shape[:2]
        warped_face = cv2.warpAffine(
            blended,
            inverse,
            (width, height),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_CONSTANT,
        )
        warped_mask = cv2.warpAffine(
            base_mask,
            inverse,
            (width, height),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
        )
        alpha = np.clip(warped_mask, 0.0, 1.0)[..., None]
        output = output * (1.0 - alpha) + warped_face.astype(np.float32) * alpha
        restored_count += 1

    return Image.fromarray(np.clip(output, 0, 255).astype(np.uint8), mode="RGB"), restored_count


def warmup_face_restorer(restorer: str = DEFAULT_FACE_RESTORER) -> dict:
    session = _get_session(restorer)
    return {
        "restorer": restorer,
        "providers": session.get_providers(),
        "inputs": [
            {"name": i.name, "shape": i.shape, "type": i.type} for i in session.get_inputs()
        ],
        "output": session.get_outputs()[0].shape,
    }
