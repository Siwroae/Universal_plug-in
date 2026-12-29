"""Lightweight post-processing to reduce overly synthetic AI rendering."""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _stable_seed(width: int, height: int) -> int:
    return ((width * 73856093) ^ (height * 19349663) ^ 0xA17E) & 0xFFFFFFFF


def _skin_mask(rgb: np.ndarray) -> np.ndarray:
    """Soft skin-likelihood map. Conservative: prefers face/neck over clothes/hair."""
    ycrcb = cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb)
    y, cr, cb = cv2.split(ycrcb)
    ycrcb_skin = (
        (cr >= 133)
        & (cr <= 180)
        & (cb >= 77)
        & (cb <= 135)
        & (y >= 50)
        & (y <= 230)
    ).astype(np.float32)

    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    h, s, v = cv2.split(hsv)
    hsv_skin = (
        ((h <= 25) | (h >= 160)) & (s >= 20) & (s <= 180) & (v >= 50) & (v <= 245)
    ).astype(np.float32)

    skin = np.maximum(ycrcb_skin, hsv_skin * 0.85)
    skin = cv2.GaussianBlur(skin, (0, 0), 3.2)
    return np.clip(skin, 0.0, 1.0)


def _suppress_dark_speckles(src: np.ndarray, strength: float, protect: np.ndarray) -> np.ndarray:
    """Remove tiny pepper-like artifacts without flattening real facial lines."""
    if strength <= 0:
        return src

    rgb_u8 = np.clip(src, 0, 255).astype(np.uint8)
    gray = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2GRAY)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    blackhat = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel).astype(np.int16) - gray.astype(np.int16)
    local_median = cv2.medianBlur(gray, 5).astype(np.int16)
    local_dark = local_median - gray.astype(np.int16)
    raw = ((blackhat > 10) | (local_dark > 12)).astype(np.uint8)

    count, labels, stats, _ = cv2.connectedComponentsWithStats(raw, 8)
    mask = np.zeros_like(raw)
    for idx in range(1, count):
        area = int(stats[idx, cv2.CC_STAT_AREA])
        w = int(stats[idx, cv2.CC_STAT_WIDTH])
        h = int(stats[idx, cv2.CC_STAT_HEIGHT])
        # Keep real eyeliner/hair strokes: they are longer or connected.
        if area <= 40 and w <= 12 and h <= 12:
            mask[labels == idx] = 255

    if not np.any(mask):
        return src

    mask = cv2.dilate(mask, kernel, iterations=1)
    repaired = cv2.medianBlur(rgb_u8, 3).astype(np.float32)
    alpha = (mask.astype(np.float32) / 255.0) * min(0.85, 0.45 + strength * 0.35)
    alpha *= np.clip(1.0 - protect, 0.0, 1.0)
    return src * (1.0 - alpha[..., None]) + repaired * alpha[..., None]


def enhance_realism(
    image: Image.Image,
    strength: float = 0.22,
    texture_strength: float = 0.18,
    grain_strength: float = 0.1,
    edge_soften: float = 0.12,
    color_natural: float = 0.12,
) -> Image.Image:
    """Add subtle photographic imperfections, mostly on skin midtones.

    Texture/grain stay off eyelashes, hair edges, and blown highlights so
    "de-AI" does not dirty makeup or create a tiled noise look.
    """
    strength = _clamp01(strength)
    if strength <= 0:
        return image.convert("RGB")

    texture_strength = _clamp01(texture_strength)
    grain_strength = _clamp01(grain_strength)
    edge_soften = _clamp01(edge_soften)
    color_natural = _clamp01(color_natural)

    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    height, width = rgb.shape[:2]
    src = rgb.astype(np.float32)

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F, ksize=3))
    edge = np.clip(lap / 42.0, 0.0, 1.0)
    edge = cv2.GaussianBlur(edge, (0, 0), 1.0)
    edge_ban = np.clip(edge * 1.55, 0.0, 1.0)

    midtone = 1.0 - np.clip(np.abs(gray / 255.0 - 0.52) * 2.1, 0.0, 1.0)
    highlight = np.clip((gray / 255.0 - 0.78) / 0.18, 0.0, 1.0)
    skin = _skin_mask(rgb)
    if float(skin.mean()) < 0.02:
        # No reliable skin: fall back to a very light midtone-only mask.
        skin = midtone * 0.35

    protect = np.clip(np.maximum(edge_ban, highlight), 0.0, 1.0)
    src = _suppress_dark_speckles(src, strength, protect)

    allow = np.clip(skin * midtone * (1.0 - protect), 0.0, 1.0)
    allow = cv2.GaussianBlur(allow, (0, 0), 1.2)

    rng = np.random.default_rng(_stable_seed(width, height))

    if texture_strength > 0:
        fine = rng.normal(0.0, 1.0, (height, width)).astype(np.float32)
        fine = cv2.GaussianBlur(fine, (0, 0), 0.35)
        amp = strength * texture_strength * 2.4
        src += fine[..., None] * allow[..., None] * amp

        color_noise = rng.normal(0.0, 1.0, (height, width, 3)).astype(np.float32)
        color_noise = cv2.GaussianBlur(color_noise, (0, 0), 11.0)
        src += color_noise * (allow[..., None] * strength * texture_strength * color_natural * 0.9)

    if grain_strength > 0:
        grain = rng.normal(0.0, 1.0, (height, width)).astype(np.float32)
        grain = cv2.GaussianBlur(grain, (0, 0), 0.55)
        amp = strength * grain_strength * 2.2
        src += grain[..., None] * allow[..., None] * amp

    if color_natural > 0:
        luma = gray[..., None]
        chroma = src - luma
        fade = 1.0 - (allow[..., None] * strength * color_natural * 0.06)
        src = luma + chroma * fade

    if edge_soften > 0:
        softened = cv2.GaussianBlur(src, (0, 0), 0.42)
        alpha = (edge * (1.0 - skin * 0.35) * strength * edge_soften * 0.14)[..., None]
        src = src * (1.0 - alpha) + softened * alpha

    return Image.fromarray(np.clip(src, 0, 255).astype(np.uint8), mode="RGB")
