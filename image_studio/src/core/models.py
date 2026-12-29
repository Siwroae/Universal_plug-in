"""Real-ESRGAN / face-restoration ONNX model registry and path helpers."""

from __future__ import annotations

import sys
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelSpec:
    id: str
    name: str
    desc: str
    filename: str
    scale: int
    # Preferred tile size for fixed-shape models; 0 = use dynamic / auto
    tile: int
    urls: tuple[str, ...]


@dataclass(frozen=True)
class FaceRestorerSpec:
    id: str
    name: str
    desc: str
    filename: str
    urls: tuple[str, ...]
    # codeformer supports fidelity weight; gfpgan ignores it
    supports_fidelity: bool = False


MODELS: dict[str, ModelSpec] = {
    "realesrgan-x4plus": ModelSpec(
        id="realesrgan-x4plus",
        name="通用 x4",
        desc="Real-ESRGAN x4plus，适合小图 / 截图",
        filename="realesrgan-x4plus.onnx",
        scale=4,
        tile=128,
        urls=(
            "https://huggingface.co/qualcomm/Real-ESRGAN-x4plus/resolve/a1b7b5ebe768638d3618cd6e7a3db60e014e8e77/Real-ESRGAN-x4plus.onnx",
            "https://hf-mirror.com/qualcomm/Real-ESRGAN-x4plus/resolve/a1b7b5ebe768638d3618cd6e7a3db60e014e8e77/Real-ESRGAN-x4plus.onnx",
        ),
    ),
    "realesrgan-x2plus": ModelSpec(
        id="realesrgan-x2plus",
        name="照片 x2",
        desc="原生 2×，大图 / 清晰人像更稳，不易过锐",
        filename="realesrgan-x2plus.onnx",
        scale=2,
        tile=128,
        urls=(
            "https://huggingface.co/tidus2102/Real-ESRGAN/resolve/main/Real-ESRGAN_x2plus.onnx",
            "https://hf-mirror.com/tidus2102/Real-ESRGAN/resolve/main/Real-ESRGAN_x2plus.onnx",
            "https://huggingface.co/huggingworld/onnx-image-models/resolve/main/2x-realesrgan-x2plus.onnx",
        ),
    ),
    "realesrgan-anime": ModelSpec(
        id="realesrgan-anime",
        name="动漫 x4",
        desc="Real-ESRGAN anime 6B，适合插画 / 二次元",
        filename="realesrgan-x4plus-anime.onnx",
        scale=4,
        tile=128,
        urls=(
            "https://huggingface.co/deepghs/imgutils-models/resolve/main/real_esrgan/RealESRGAN_x4plus_anime_6B.onnx",
            "https://hf-mirror.com/deepghs/imgutils-models/resolve/main/real_esrgan/RealESRGAN_x4plus_anime_6B.onnx",
        ),
    ),
}


DEFAULT_MODEL_ID = "realesrgan-x4plus"
DEFAULT_FACE_RESTORER = "codeformer"

DETECTOR_FILENAME = "face_detection_yunet_2023mar.onnx"
DETECTOR_URLS = (
    "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
)

FACE_RESTORERS: dict[str, FaceRestorerSpec] = {
    "codeformer": FaceRestorerSpec(
        id="codeformer",
        name="CodeFormer（推荐）",
        desc="眼睛与身份保留更好，可调保真度",
        filename="codeformer.onnx",
        urls=(
            "https://hf-mirror.com/facefusion/models-3.0.0/resolve/main/codeformer.onnx",
            "https://huggingface.co/facefusion/models-3.0.0/resolve/main/codeformer.onnx",
            "https://huggingface.co/yuvraj108c/codeformer-onnx/resolve/main/codeformer.onnx",
        ),
        supports_fidelity=True,
    ),
    "gfpgan": FaceRestorerSpec(
        id="gfpgan",
        name="GFPGAN v1.4",
        desc="细节更强，但眼睛更容易画过头",
        filename="GFPGANv1.4.onnx",
        urls=(
            "https://huggingface.co/Neus/GFPGANv1.4/resolve/main/GFPGANv1.4.onnx",
            "https://huggingface.co/HowToSD/GFPGAN-ONNX/resolve/main/GFPGANv1.4.onnx",
        ),
        supports_fidelity=False,
    ),
}


def project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def writable_models_dir() -> Path:
    """Preferred target for lazy model downloads."""
    if getattr(sys, "frozen", False):
        beside = Path(sys.executable).resolve().parent / "models" / "upscale"
        if beside.exists():
            return beside
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return Path(local) / "ImageStudio" / "models" / "upscale"
        return Path.home() / "AppData" / "Local" / "ImageStudio" / "models" / "upscale"
    return project_root() / "models" / "upscale"


def _model_search_dirs() -> list[Path]:
    dirs = [writable_models_dir()]
    if getattr(sys, "frozen", False):
        meipass = Path(sys._MEIPASS) / "models" / "upscale"  # type: ignore[attr-defined]
        dirs.append(meipass)
    else:
        # Smooth migration: reuse models already downloaded by the old app.
        dirs.append(project_root().parent / "image_upscale" / "models" / "upscale")
    out: list[Path] = []
    for d in dirs:
        if d not in out:
            out.append(d)
    return out


def models_dir() -> Path:
    """Return the first directory containing ONNX models, else the writable target."""
    for directory in _model_search_dirs():
        if directory.exists() and any(directory.glob("*.onnx")):
            return directory
    return writable_models_dir()


def resolve_model_file(filename: str) -> Path:
    """Find a model file across search dirs; fall back to the writable target."""
    for directory in _model_search_dirs():
        path = directory / filename
        if path.is_file():
            return path
    return writable_models_dir() / filename


def model_path(model_id: str) -> Path:
    spec = MODELS.get(model_id) or MODELS[DEFAULT_MODEL_ID]
    return resolve_model_file(spec.filename)


def detector_path() -> Path:
    return resolve_model_file(DETECTOR_FILENAME)


def face_restorer_path(restorer_id: str) -> Path:
    spec = FACE_RESTORERS.get(restorer_id)
    if spec is None:
        raise KeyError(f"未知人脸修复器: {restorer_id}")
    return resolve_model_file(spec.filename)


def face_model_path(kind: str) -> Path:
    """Backward-compatible helper used by older callers."""
    if kind == "detector":
        return detector_path()
    if kind in ("restorer", "codeformer"):
        return face_restorer_path(DEFAULT_FACE_RESTORER)
    if kind == "gfpgan":
        return face_restorer_path("gfpgan")
    raise KeyError(f"未知人脸模型: {kind}")


def _file_ready(path: Path, min_size: int = 100_000) -> bool:
    return path.is_file() and path.stat().st_size > min_size


def list_face_restorers() -> list[dict]:
    out = []
    for spec in FACE_RESTORERS.values():
        path = resolve_model_file(spec.filename)
        out.append(
            {
                "id": spec.id,
                "name": spec.name,
                "desc": spec.desc,
                "filename": spec.filename,
                "supports_fidelity": spec.supports_fidelity,
                "ready": _file_ready(path, 1_000_000),
                "path": str(path),
                "size_bytes": path.stat().st_size if path.is_file() else 0,
            }
        )
    return out


def face_models_status() -> dict:
    det = detector_path()
    restorers = list_face_restorers()
    any_restorer = any(r["ready"] for r in restorers)
    return {
        "ready": _file_ready(det, 100_000) and any_restorer,
        "default_restorer": DEFAULT_FACE_RESTORER,
        "detector": {
            "filename": det.name,
            "path": str(det),
            "ready": _file_ready(det, 100_000),
            "size_bytes": det.stat().st_size if det.is_file() else 0,
        },
        "restorers": restorers,
        "files": {
            "detector": {
                "filename": det.name,
                "path": str(det),
                "ready": _file_ready(det, 100_000),
                "size_bytes": det.stat().st_size if det.is_file() else 0,
            },
            **{
                r["id"]: {
                    "filename": r["filename"],
                    "path": r["path"],
                    "ready": r["ready"],
                    "size_bytes": r["size_bytes"],
                }
                for r in restorers
            },
        },
    }


def list_models() -> list[dict]:
    out = []
    for spec in MODELS.values():
        path = resolve_model_file(spec.filename)
        out.append(
            {
                "id": spec.id,
                "name": spec.name,
                "desc": spec.desc,
                "scale": spec.scale,
                "tile": spec.tile,
                "filename": spec.filename,
                "ready": path.is_file() and path.stat().st_size > 1_000_000,
                "path": str(path),
                "size_bytes": path.stat().st_size if path.is_file() else 0,
            }
        )
    return out


def get_spec(model_id: str) -> ModelSpec:
    if model_id not in MODELS:
        raise KeyError(f"未知模型: {model_id}")
    return MODELS[model_id]


def get_face_restorer_spec(restorer_id: str) -> FaceRestorerSpec:
    if restorer_id not in FACE_RESTORERS:
        raise KeyError(f"未知人脸修复器: {restorer_id}")
    return FACE_RESTORERS[restorer_id]
