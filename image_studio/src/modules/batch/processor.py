"""Image batch processing: format convert, resize, crop."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageOps

from src.modules.batch.effects import EffectOptions, apply_effects

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".ico"}

FORMAT_MAP = {
    "jpeg": ("JPEG", ".jpg"),
    "jpg": ("JPEG", ".jpg"),
    "png": ("PNG", ".png"),
    "webp": ("WEBP", ".webp"),
    "bmp": ("BMP", ".bmp"),
    "tiff": ("TIFF", ".tiff"),
    "gif": ("GIF", ".gif"),
}


class ResizeMode(str, Enum):
    NONE = "none"
    EXACT = "exact"  # stretch to exact WxH
    FIT = "fit"  # fit inside WxH, keep aspect
    FILL = "fill"  # cover WxH then center-crop
    SCALE = "scale"  # multiply by factor
    MAX = "max"  # limit longest side


class CropMode(str, Enum):
    NONE = "none"
    RECT = "rect"  # relative 0-1 box applied to all
    RATIO = "ratio"  # center crop to aspect ratio
    PER_IMAGE = "per_image"  # per-file relative boxes


@dataclass
class CropRect:
    x: float  # 0-1 relative to image width
    y: float
    w: float
    h: float

    def clamp(self) -> CropRect:
        x = max(0.0, min(1.0, self.x))
        y = max(0.0, min(1.0, self.y))
        w = max(0.01, min(1.0 - x, self.w))
        h = max(0.01, min(1.0 - y, self.h))
        return CropRect(x, y, w, h)


@dataclass
class ProcessOptions:
    output_format: str = "keep"  # keep | jpeg | png | webp | bmp | tiff
    quality: int = 90
    resize_mode: str = ResizeMode.NONE.value
    width: int = 0
    height: int = 0
    scale: float = 1.0
    max_side: int = 0
    crop_mode: str = CropMode.NONE.value
    crop: CropRect | None = None
    crop_ratio: str = ""  # e.g. "16:9"
    per_image_crops: dict[str, CropRect] = field(default_factory=dict)
    keep_exif: bool = False
    overwrite: bool = False
    name_suffix: str = ""
    effects: EffectOptions = field(default_factory=EffectOptions)


@dataclass
class ImageInfo:
    path: str
    name: str
    width: int
    height: int
    format: str
    size_bytes: int


# index(1-based), total, path, error|None, phase("start"|"done"), output|None
ProgressCallback = Callable[[int, int, str, str | None, str, str | None], None]


def list_images(directory: str, recursive: bool = False) -> list[ImageInfo]:
    root = Path(directory)
    if not root.is_dir():
        return []

    paths: list[Path] = []
    if recursive:
        for p in root.rglob("*"):
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS:
                paths.append(p)
    else:
        for p in root.iterdir():
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS:
                paths.append(p)

    results: list[ImageInfo] = []
    for p in sorted(paths, key=lambda x: x.name.lower()):
        info = get_image_info(str(p))
        if info:
            results.append(info)
    return results


def get_image_info(path: str) -> ImageInfo | None:
    p = Path(path)
    if not p.is_file():
        return None
    try:
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im)
            return ImageInfo(
                path=str(p.resolve()),
                name=p.name,
                width=im.width,
                height=im.height,
                format=(im.format or p.suffix.lstrip(".")).upper(),
                size_bytes=p.stat().st_size,
            )
    except Exception:
        return None


def make_preview_bytes(path: str, max_side: int = 1200, fmt: str = "JPEG") -> bytes | None:
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)
            im = im.convert("RGB") if fmt.upper() in ("JPEG", "JPG") else im.convert("RGBA") if im.mode in ("P", "LA") else im
            w, h = im.size
            if max(w, h) > max_side:
                scale = max_side / max(w, h)
                im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            save_fmt = "JPEG" if fmt.upper() in ("JPEG", "JPG") else "PNG"
            kwargs: dict[str, Any] = {"format": save_fmt}
            if save_fmt == "JPEG":
                kwargs["quality"] = 85
                kwargs["optimize"] = True
            im.save(buf, **kwargs)
            return buf.getvalue()
    except Exception:
        return None


def render_preview_image(
    path: str,
    options: ProcessOptions | None = None,
    max_side: int = 1000,
    apply_geometry: bool = True,
) -> Image.Image | None:
    """Load image, optionally apply crop/resize/effects for live preview."""
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)
            work = im.copy()
        if options and apply_geometry:
            work = _apply_crop(work, options, str(Path(path).resolve()))
            # for preview, skip heavy resize exact unless needed — still apply effects on cropped
        if options:
            work = apply_effects(work, options.effects)
        w, h = work.size
        if max(w, h) > max_side:
            scale = max_side / max(w, h)
            work = work.resize(
                (max(1, int(w * scale)), max(1, int(h * scale))),
                Image.Resampling.LANCZOS,
            )
        return work
    except Exception:
        return None


def image_to_jpeg_bytes(im: Image.Image, quality: int = 85) -> bytes:
    rgb = im.convert("RGB") if im.mode != "RGB" else im
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def _parse_ratio(ratio: str) -> float | None:
    ratio = ratio.strip().replace("：", ":")
    if not ratio or ":" not in ratio:
        return None
    a, b = ratio.split(":", 1)
    try:
        aw, ah = float(a), float(b)
        if aw <= 0 or ah <= 0:
            return None
        return aw / ah
    except ValueError:
        return None


def _apply_crop(im: Image.Image, options: ProcessOptions, source_path: str) -> Image.Image:
    mode = options.crop_mode
    if mode == CropMode.NONE.value:
        return im

    w, h = im.size
    rect: CropRect | None = None

    if mode == CropMode.PER_IMAGE.value:
        rect = options.per_image_crops.get(source_path) or options.per_image_crops.get(Path(source_path).name)
    elif mode == CropMode.RECT.value:
        rect = options.crop
    elif mode == CropMode.RATIO.value:
        target = _parse_ratio(options.crop_ratio)
        if target is None:
            return im
        current = w / h
        if current > target:
            # too wide -> crop sides
            new_w = int(h * target)
            x = (w - new_w) / 2 / w
            rect = CropRect(x, 0.0, new_w / w, 1.0)
        else:
            new_h = int(w / target)
            y = (h - new_h) / 2 / h
            rect = CropRect(0.0, y, 1.0, new_h / h)

    if rect is None:
        return im

    rect = rect.clamp()
    left = int(rect.x * w)
    top = int(rect.y * h)
    right = int((rect.x + rect.w) * w)
    bottom = int((rect.y + rect.h) * h)
    left = max(0, min(w - 1, left))
    top = max(0, min(h - 1, top))
    right = max(left + 1, min(w, right))
    bottom = max(top + 1, min(h, bottom))
    return im.crop((left, top, right, bottom))


def _apply_resize(im: Image.Image, options: ProcessOptions) -> Image.Image:
    mode = options.resize_mode
    if mode == ResizeMode.NONE.value:
        return im

    w, h = im.size
    resampling = Image.Resampling.LANCZOS

    if mode == ResizeMode.SCALE.value:
        factor = options.scale if options.scale > 0 else 1.0
        if abs(factor - 1.0) < 1e-6:
            return im
        return im.resize((max(1, int(w * factor)), max(1, int(h * factor))), resampling)

    if mode == ResizeMode.MAX.value:
        max_side = options.max_side or max(options.width, options.height)
        if max_side <= 0 or max(w, h) <= max_side:
            return im
        scale = max_side / max(w, h)
        return im.resize((max(1, int(w * scale)), max(1, int(h * scale))), resampling)

    tw, th = options.width, options.height
    if tw <= 0 and th <= 0:
        return im
    if tw <= 0:
        tw = max(1, int(w * (th / h)))
    if th <= 0:
        th = max(1, int(h * (tw / w)))

    if mode == ResizeMode.EXACT.value:
        return im.resize((tw, th), resampling)

    if mode == ResizeMode.FIT.value:
        return ImageOps.contain(im, (tw, th), method=resampling)

    if mode == ResizeMode.FILL.value:
        return ImageOps.fit(im, (tw, th), method=resampling, centering=(0.5, 0.5))

    return im


def _resolve_output(src: Path, output_dir: Path, options: ProcessOptions) -> Path:
    fmt_key = options.output_format.lower()
    if fmt_key == "keep":
        ext = src.suffix.lower() or ".png"
        if ext == ".jpeg":
            ext = ".jpg"
    else:
        _, ext = FORMAT_MAP.get(fmt_key, ("PNG", ".png"))

    stem = src.stem
    if options.name_suffix:
        stem = f"{stem}{options.name_suffix}"

    out = output_dir / f"{stem}{ext}"
    if options.overwrite or not out.exists():
        return out

    i = 1
    while True:
        candidate = output_dir / f"{stem}_{i}{ext}"
        if not candidate.exists():
            return candidate
        i += 1


def process_one(src_path: str, output_dir: str, options: ProcessOptions) -> str:
    src = Path(src_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        exif = im.info.get("exif") if options.keep_exif else None

        im = _apply_crop(im, options, str(src.resolve()))
        im = _apply_resize(im, options)
        im = apply_effects(im, options.effects)

        fmt_key = options.output_format.lower()
        if fmt_key == "keep":
            fmt_name = (im.format or src.suffix.lstrip(".")).upper()
            if fmt_name in ("JPG", "JPEG"):
                pil_fmt, _ = FORMAT_MAP["jpeg"]
            elif fmt_name in FORMAT_MAP:
                pil_fmt, _ = FORMAT_MAP[fmt_name.lower()]
            else:
                pil_fmt = "PNG"
        else:
            pil_fmt, _ = FORMAT_MAP.get(fmt_key, ("PNG", ".png"))

        # mode conversion
        if pil_fmt == "JPEG":
            if im.mode in ("RGBA", "LA", "P"):
                background = Image.new("RGB", im.size, (255, 255, 255))
                if im.mode == "P":
                    im = im.convert("RGBA")
                background.paste(im, mask=im.split()[-1] if im.mode in ("RGBA", "LA") else None)
                im = background
            elif im.mode != "RGB":
                im = im.convert("RGB")
        elif pil_fmt == "BMP" and im.mode not in ("RGB", "L"):
            im = im.convert("RGB")

        out_path = _resolve_output(src, out_dir, options)
        save_kwargs: dict[str, Any] = {}
        if pil_fmt in ("JPEG", "WEBP") and options.quality:
            save_kwargs["quality"] = max(1, min(100, options.quality))
        if pil_fmt == "JPEG":
            save_kwargs["optimize"] = True
        if pil_fmt == "PNG":
            save_kwargs["optimize"] = True
        if exif and pil_fmt in ("JPEG", "WEBP"):
            save_kwargs["exif"] = exif

        im.save(out_path, format=pil_fmt, **save_kwargs)
        return str(out_path)


def process_batch(
    files: list[str],
    output_dir: str,
    options: ProcessOptions,
    on_progress: ProgressCallback | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    total = len(files)
    ok = 0
    failed: list[dict[str, str]] = []
    outputs: list[str] = []

    for i, path in enumerate(files):
        if should_stop and should_stop():
            break
        idx = i + 1
        if on_progress:
            on_progress(idx, total, path, None, "start", None)
        try:
            out = process_one(path, output_dir, options)
            ok += 1
            outputs.append(out)
            if on_progress:
                on_progress(idx, total, path, None, "done", out)
        except Exception as e:
            failed.append({"path": path, "error": str(e)})
            if on_progress:
                on_progress(idx, total, path, str(e), "done", None)

    return {
        "total": total,
        "success": ok,
        "failed": failed,
        "outputs": outputs,
        "cancelled": bool(should_stop and should_stop() and ok + len(failed) < total),
    }
