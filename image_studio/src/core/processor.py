"""Batch image upscaling processor."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from src.core.errors import CancelledError
from src.core.face_restore import restore_faces
from src.core.models import DEFAULT_FACE_RESTORER, DEFAULT_MODEL_ID, get_spec
from src.core.realism import enhance_realism
from src.core.upscale import upscale_image

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif"}

FORMAT_MAP = {
    "jpeg": ("JPEG", ".jpg"),
    "jpg": ("JPEG", ".jpg"),
    "png": ("PNG", ".png"),
    "webp": ("WEBP", ".webp"),
    "bmp": ("BMP", ".bmp"),
    "tiff": ("TIFF", ".tiff"),
}


@dataclass
class ProcessOptions:
    model_id: str = DEFAULT_MODEL_ID
    scale: int = 4  # 2 or 4
    output_format: str = "png"  # keep | jpeg | png | webp
    quality: int = 95
    tile_size: int = 0  # 0 = auto
    overlap: int = 24
    tile_workers: int = 0  # 0 = auto, 1-4 = manual
    face_restore: bool = False
    face_restorer: str = DEFAULT_FACE_RESTORER
    face_strength: float = 0.25
    face_fidelity: float = 0.9
    face_eye_protect: float = 0.98
    realism_enable: bool = False
    realism_strength: float = 0.22
    realism_texture: float = 0.18
    realism_grain: float = 0.1
    realism_edge: float = 0.12
    realism_color: float = 0.12
    overwrite: bool = False
    name_suffix: str = "_x4"


@dataclass
class ImageInfo:
    path: str
    name: str
    width: int
    height: int
    format: str
    size_bytes: int


# index, total, path, error, phase(start|tile|face|realism|done), output, tile_current, tile_total, detail
ProgressCallback = Callable[
    [int, int, str, str | None, str, str | None, int, int, str],
    None,
]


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
            im = im.convert("RGB") if fmt.upper() in ("JPEG", "JPG") else im
            w, h = im.size
            if max(w, h) > max_side:
                scale = max_side / max(w, h)
                im = im.resize(
                    (max(1, int(w * scale)), max(1, int(h * scale))),
                    Image.Resampling.LANCZOS,
                )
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


def image_to_jpeg_bytes(im: Image.Image, quality: int = 85) -> bytes:
    rgb = im.convert("RGB") if im.mode != "RGB" else im
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def _preview_restore_face_crop(
    full_rgb: Image.Image,
    preview_up: Image.Image,
    downscale: float,
    out_scale: int,
    model_id: str,
    face_restorer: str,
    face_strength: float,
    face_fidelity: float,
    face_eye_protect: float,
) -> tuple[Image.Image, int]:
    """Restore a high-res face crop and soft-paste into the preview canvas.

    Used when the whole-image preview face is too small for CodeFormer.
    """
    import numpy as np

    from src.core.face_restore import _detect_landmarks, _interocular

    full_arr = np.asarray(full_rgb.convert("RGB"), dtype=np.uint8)
    landmarks = _detect_landmarks(full_arr)
    if not landmarks:
        return preview_up, 0

    points = max(landmarks, key=_interocular)
    iod = _interocular(points)
    if iod < 12:
        return preview_up, 0

    cx = float(points[:, 0].mean())
    cy = float(points[:, 1].mean())
    half = max(iod * 2.8, 64.0)
    fw, fh = full_rgb.size
    x0 = max(0, int(cx - half))
    y0 = max(0, int(cy - half))
    x1 = min(fw, int(cx + half))
    y1 = min(fh, int(cy + half))
    if x1 - x0 < 32 or y1 - y0 < 32:
        return preview_up, 0

    # Keep crop large enough after upscale so restore gate passes.
    crop = full_rgb.crop((x0, y0, x1, y1))
    cw, ch = crop.size
    target = 220
    if max(cw, ch) < target:
        s = target / max(cw, ch)
        crop = crop.resize(
            (max(1, int(cw * s)), max(1, int(ch * s))),
            Image.Resampling.LANCZOS,
        )

    crop_up = upscale_image(crop, model_id=model_id, out_scale=out_scale, tile_size=None)
    restored, n = restore_faces(
        crop_up,
        strength=face_strength,
        fidelity=face_fidelity,
        restorer=face_restorer,
        eye_protect=face_eye_protect,
        min_interocular=36.0,
    )
    if n <= 0:
        return preview_up, 0

    # Map full-image crop box into the downscaled→upscaled preview space.
    px0 = int(round(x0 * downscale * out_scale))
    py0 = int(round(y0 * downscale * out_scale))
    px1 = int(round(x1 * downscale * out_scale))
    py1 = int(round(y1 * downscale * out_scale))
    pw, ph = preview_up.size
    px0, py0 = max(0, px0), max(0, py0)
    px1, py1 = min(pw, px1), min(ph, py1)
    if px1 - px0 < 8 or py1 - py0 < 8:
        return preview_up, 0

    paste = restored.resize((px1 - px0, py1 - py0), Image.Resampling.LANCZOS)
    base = preview_up.convert("RGB").copy()
    # Soft elliptical alpha so the crop edge does not look stamped on.
    mask = Image.new("L", paste.size, 0)
    draw = ImageDraw.Draw(mask)
    mw, mh = paste.size
    draw.ellipse((int(mw * 0.06), int(mh * 0.06), int(mw * 0.94), int(mh * 0.94)), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=max(2, mw // 28)))
    base.paste(paste, (px0, py0), mask)
    return base, n


def render_upscale_preview(
    path: str,
    model_id: str,
    scale: int = 4,
    max_side: int = 240,
    face_restore: bool = False,
    face_restorer: str = DEFAULT_FACE_RESTORER,
    face_strength: float = 0.4,
    face_fidelity: float = 0.85,
    face_eye_protect: float = 0.92,
    realism_enable: bool = False,
    realism_strength: float = 0.35,
    realism_texture: float = 0.35,
    realism_grain: float = 0.25,
) -> tuple[Image.Image, Image.Image, dict] | None:
    """Fast AI preview.

    Tiny full-body faces are not warped to 512 on the preview canvas
    (that collapses identity). Instead we restore a face crop and paste it
    back, or skip restore entirely if detection fails.
    """
    meta = {
        "faces_restored": 0,
        "face_mode": "none",  # none | direct | crop | skipped
        "note": "",
    }
    try:
        with Image.open(path) as im:
            full = ImageOps.exif_transpose(im).convert("RGB")
            # When face restore is requested, keep more resolution so faces
            # are less likely to fall below the safe interocular threshold.
            side = max(max_side, 280 if face_restore else max_side)
            w, h = full.size
            downscale = 1.0
            work = full
            if max(w, h) > side:
                downscale = side / max(w, h)
                work = full.resize(
                    (max(1, int(w * downscale)), max(1, int(h * downscale))),
                    Image.Resampling.LANCZOS,
                )
            original = work.copy()
            up = upscale_image(work, model_id=model_id, out_scale=scale, tile_size=None)
            if face_restore:
                # Preview uses a stricter gate than batch export.
                up2, n = restore_faces(
                    up,
                    strength=face_strength,
                    fidelity=face_fidelity,
                    restorer=face_restorer,
                    eye_protect=face_eye_protect,
                    min_interocular=48.0,
                )
                if n > 0:
                    up = up2
                    meta["faces_restored"] = n
                    meta["face_mode"] = "direct"
                else:
                    up, n = _preview_restore_face_crop(
                        full,
                        up,
                        downscale=downscale,
                        out_scale=scale,
                        model_id=model_id,
                        face_restorer=face_restorer,
                        face_strength=face_strength,
                        face_fidelity=face_fidelity,
                        face_eye_protect=face_eye_protect,
                    )
                    if n > 0:
                        meta["faces_restored"] = n
                        meta["face_mode"] = "crop"
                        meta["note"] = "全身照人脸偏小，已用人脸裁切预览修复"
                    else:
                        meta["face_mode"] = "skipped"
                        meta["note"] = "人脸过小，试跑已跳过修复（正式导出仍会按整图修复）"
            if realism_enable:
                up = enhance_realism(
                    up,
                    strength=realism_strength,
                    texture_strength=realism_texture,
                    grain_strength=realism_grain,
                )
            return original, up, meta
    except Exception:
        return None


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


def process_one(
    src_path: str,
    output_dir: str,
    options: ProcessOptions,
    on_progress: ProgressCallback | None = None,
    index: int = 1,
    total: int = 1,
    should_stop: Callable[[], bool] | None = None,
) -> str:
    src = Path(src_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    def _emit(phase: str, tile_current: int = 0, tile_total: int = 0, detail: str = "") -> None:
        if on_progress:
            on_progress(
                index,
                total,
                src_path,
                None,
                phase,
                None,
                tile_current,
                tile_total,
                detail,
            )

    if should_stop and should_stop():
        raise CancelledError("已取消")

    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        tile = options.tile_size if options.tile_size > 0 else None
        try:
            model_scale = get_spec(options.model_id).scale
        except Exception:
            model_scale = options.scale
        out_scale = min(options.scale, model_scale) if options.scale > 0 else model_scale

        def _on_tile(cur: int, tile_total: int) -> None:
            _emit("tile", cur, tile_total, f"超分分块 {cur}/{tile_total}")

        up = upscale_image(
            im,
            model_id=options.model_id,
            out_scale=out_scale,
            tile_size=tile,
            overlap=options.overlap,
            tile_workers=options.tile_workers,
            on_tile_progress=_on_tile,
            should_stop=should_stop,
        )
        if options.face_restore:
            if should_stop and should_stop():
                raise CancelledError("已取消")
            _emit("face", 0, 0, f"人脸修复中（{options.face_restorer}）…")
            up, _ = restore_faces(
                up,
                strength=options.face_strength,
                fidelity=options.face_fidelity,
                restorer=options.face_restorer,
                eye_protect=options.face_eye_protect,
                min_interocular=36.0,
                should_stop=should_stop,
            )

        if options.realism_enable:
            if should_stop and should_stop():
                raise CancelledError("已取消")
            _emit("realism", 0, 0, "真实感增强中…")
            up = enhance_realism(
                up,
                strength=options.realism_strength,
                texture_strength=options.realism_texture,
                grain_strength=options.realism_grain,
                edge_soften=options.realism_edge,
                color_natural=options.realism_color,
            )

        fmt_key = options.output_format.lower()
        if fmt_key == "keep":
            fmt_name = (src.suffix.lstrip(".")).lower()
            if fmt_name in ("jpg", "jpeg"):
                pil_fmt = "JPEG"
            elif fmt_name in FORMAT_MAP:
                pil_fmt, _ = FORMAT_MAP[fmt_name]
            else:
                pil_fmt = "PNG"
        else:
            pil_fmt, _ = FORMAT_MAP.get(fmt_key, ("PNG", ".png"))

        out_img = up
        if pil_fmt == "JPEG" and out_img.mode != "RGB":
            out_img = out_img.convert("RGB")

        out_path = _resolve_output(src, out_dir, options)
        save_kwargs: dict[str, Any] = {}
        if pil_fmt in ("JPEG", "WEBP") and options.quality:
            save_kwargs["quality"] = max(1, min(100, options.quality))
        if pil_fmt == "JPEG":
            save_kwargs["optimize"] = True
        if pil_fmt == "PNG":
            save_kwargs["optimize"] = True

        out_img.save(out_path, format=pil_fmt, **save_kwargs)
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

    cancelled = False
    for i, path in enumerate(files):
        if should_stop and should_stop():
            cancelled = True
            break
        idx = i + 1
        if on_progress:
            on_progress(idx, total, path, None, "start", None, 0, 0, "准备中…")
        try:
            out = process_one(
                path,
                output_dir,
                options,
                on_progress=on_progress,
                index=idx,
                total=total,
                should_stop=should_stop,
            )
            ok += 1
            outputs.append(out)
            if on_progress:
                on_progress(idx, total, path, None, "done", out, 0, 0, "完成")
        except CancelledError:
            cancelled = True
            if on_progress:
                on_progress(idx, total, path, None, "cancelled", None, 0, 0, "已取消")
            break
        except Exception as e:
            failed.append({"path": path, "error": str(e)})
            if on_progress:
                on_progress(idx, total, path, str(e), "done", None, 0, 0, "失败")

    return {
        "total": total,
        "success": ok,
        "failed": failed,
        "outputs": outputs,
        "cancelled": cancelled or bool(should_stop and should_stop() and ok + len(failed) < total),
    }
