"""尺寸筛选预设。"""

from __future__ import annotations

from typing import Any

PRESETS: dict[str, dict[str, Any]] = {
    "any": {"min_w": 0, "min_h": 0, "ratio": None, "atleast": "", "ratios": "", "booru": ""},
    "720p": {"min_w": 1280, "min_h": 720, "ratio": None, "atleast": "1280x720", "ratios": "", "booru": "width:>=1280 height:>=720"},
    "1080p": {"min_w": 1920, "min_h": 1080, "ratio": None, "atleast": "1920x1080", "ratios": "", "booru": "width:>=1920 height:>=1080"},
    "1440p": {"min_w": 2560, "min_h": 1440, "ratio": None, "atleast": "2560x1440", "ratios": "", "booru": "width:>=2560 height:>=1440"},
    "4k": {"min_w": 3840, "min_h": 2160, "ratio": None, "atleast": "3840x2160", "ratios": "", "booru": "width:>=3840 height:>=2160"},
    "16x9": {"min_w": 1280, "min_h": 720, "ratio": 16 / 9, "atleast": "1280x720", "ratios": "16x9", "booru": "width:>=1280"},
    "9x16": {"min_w": 720, "min_h": 1280, "ratio": 9 / 16, "atleast": "720x1280", "ratios": "9x16", "booru": "height:>=1280"},
    "21x9": {"min_w": 2560, "min_h": 1080, "ratio": 21 / 9, "atleast": "2560x1080", "ratios": "21x9", "booru": "width:>=2560"},
}


def resolve_size(size: str) -> dict[str, Any]:
    return dict(PRESETS.get(size) or PRESETS["any"])
