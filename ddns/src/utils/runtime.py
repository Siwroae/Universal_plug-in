"""Runtime helpers for development and PyInstaller builds."""

import sys
from pathlib import Path


def is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def get_bundle_dir() -> Path:
    if is_frozen():
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent.parent


def get_resource_paths(filename: str, *, base_dir: Path | None = None) -> list[Path]:
    root = base_dir or Path(__file__).resolve().parent.parent.parent
    candidates = [root / "resources" / filename]
    if is_frozen():
        candidates.insert(0, get_bundle_dir() / "resources" / filename)
    return candidates
