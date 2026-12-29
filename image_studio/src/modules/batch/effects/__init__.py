"""Image effects: basic adjust, sharpen, preset filters."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from PIL import Image, ImageEnhance, ImageOps


@dataclass
class EffectOptions:
    # basic adjust: brightness/contrast/saturation use 100 as neutral
    brightness: int = 100  # 0-200, 100 = original
    contrast: int = 100
    saturation: int = 100
    sharpen: int = 0  # 0-100
    # filters
    filter_id: str = "none"
    filter_strength: int = 100  # 0-100, blend original↔filter
    # auto
    auto_contrast: bool = False

    def has_any(self) -> bool:
        return (
            self.brightness != 100
            or self.contrast != 100
            or self.saturation != 100
            or self.sharpen > 0
            or (self.filter_id and self.filter_id != "none" and self.filter_strength > 0)
            or self.auto_contrast
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


FILTER_PRESETS: list[dict[str, str]] = [
    {"id": "none", "name": "原图", "desc": "不应用滤镜"},
    {"id": "warm", "name": "暖阳", "desc": "偏暖黄，适合人像/日落"},
    {"id": "cool", "name": "冷青", "desc": "偏青蓝，清爽冷静"},
    {"id": "bw", "name": "黑白", "desc": "经典灰度"},
    {"id": "fade", "name": "褪色", "desc": "低饱和复古褪色"},
    {"id": "contrast", "name": "高对比", "desc": "更有冲击力"},
    {"id": "cream", "name": "奶油", "desc": "柔和提亮，偏奶茶色"},
    {"id": "cinema", "name": "电影", "desc": "青橙对比电影感"},
    {"id": "vivid", "name": "鲜艳", "desc": "提高饱和与明快度"},
]


def list_filters() -> list[dict[str, str]]:
    return list(FILTER_PRESETS)


def _ensure_rgba_or_rgb(im: Image.Image) -> Image.Image:
    if im.mode in ("RGB", "RGBA"):
        return im
    if im.mode in ("LA", "L"):
        return im.convert("RGBA" if "A" in im.mode else "RGB")
    if im.mode == "P":
        return im.convert("RGBA")
    return im.convert("RGB")


def _blend(original: Image.Image, filtered: Image.Image, strength: int) -> Image.Image:
    s = max(0, min(100, strength)) / 100.0
    if s <= 0:
        return original
    if s >= 1:
        return filtered
    if original.mode != filtered.mode:
        filtered = filtered.convert(original.mode)
    return Image.blend(original, filtered, s)


def _tint(im: Image.Image, color: tuple[int, int, int], alpha: float) -> Image.Image:
    """Soft color overlay."""
    base = im.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (*color, int(255 * max(0.0, min(1.0, alpha)))))
    return Image.alpha_composite(base, overlay).convert(im.mode if im.mode in ("RGB", "RGBA") else "RGB")


def apply_filter(im: Image.Image, filter_id: str, strength: int = 100) -> Image.Image:
    fid = (filter_id or "none").lower()
    if fid == "none" or strength <= 0:
        return im

    src = _ensure_rgba_or_rgb(im)
    out = src

    if fid == "warm":
        warm = ImageEnhance.Color(src).enhance(1.05)
        warm = ImageEnhance.Brightness(warm).enhance(1.03)
        warm = _tint(warm, (255, 170, 80), 0.12)
        out = warm
    elif fid == "cool":
        cool = ImageEnhance.Color(src).enhance(1.05)
        cool = _tint(cool, (80, 160, 255), 0.12)
        cool = ImageEnhance.Contrast(cool).enhance(1.05)
        out = cool
    elif fid == "bw":
        out = ImageOps.grayscale(src).convert(src.mode)
    elif fid == "fade":
        faded = ImageEnhance.Color(src).enhance(0.55)
        faded = ImageEnhance.Contrast(faded).enhance(0.88)
        faded = ImageEnhance.Brightness(faded).enhance(1.08)
        faded = _tint(faded, (240, 230, 210), 0.10)
        out = faded
    elif fid == "contrast":
        out = ImageEnhance.Contrast(src).enhance(1.35)
        out = ImageEnhance.Color(out).enhance(1.08)
    elif fid == "cream":
        cream = ImageEnhance.Color(src).enhance(0.85)
        cream = ImageEnhance.Brightness(cream).enhance(1.08)
        cream = _tint(cream, (255, 236, 210), 0.14)
        out = cream
    elif fid == "cinema":
        cinema = _tint(src, (40, 80, 120), 0.10)
        cinema = _tint(cinema, (255, 140, 60), 0.08)
        cinema = ImageEnhance.Contrast(cinema).enhance(1.12)
        out = cinema
    elif fid == "vivid":
        out = ImageEnhance.Color(src).enhance(1.35)
        out = ImageEnhance.Contrast(out).enhance(1.1)
    else:
        return im

    return _blend(src, out, strength)


def apply_basic_adjust(
    im: Image.Image,
    brightness: int = 100,
    contrast: int = 100,
    saturation: int = 100,
    sharpen: int = 0,
    auto_contrast: bool = False,
) -> Image.Image:
    out = _ensure_rgba_or_rgb(im)
    if auto_contrast:
        if out.mode == "RGBA":
            rgb = out.convert("RGB")
            rgb = ImageOps.autocontrast(rgb)
            a = out.getchannel("A")
            out = rgb.convert("RGBA")
            out.putalpha(a)
        else:
            out = ImageOps.autocontrast(out.convert("RGB"))

    if brightness != 100:
        out = ImageEnhance.Brightness(out).enhance(max(0.0, brightness / 100.0))
    if contrast != 100:
        out = ImageEnhance.Contrast(out).enhance(max(0.0, contrast / 100.0))
    if saturation != 100:
        out = ImageEnhance.Color(out).enhance(max(0.0, saturation / 100.0))

    if sharpen > 0:
        amount = max(0, min(100, sharpen))
        out = ImageEnhance.Sharpness(out).enhance(1.0 + amount / 50.0)

    return out


def apply_effects(im: Image.Image, options: EffectOptions) -> Image.Image:
    """Apply basic adjustment, then preset filter."""
    if not options.has_any():
        return im

    out = apply_basic_adjust(
        im,
        brightness=options.brightness,
        contrast=options.contrast,
        saturation=options.saturation,
        sharpen=options.sharpen,
        auto_contrast=options.auto_contrast,
    )
    out = apply_filter(out, options.filter_id, options.filter_strength)
    return out
