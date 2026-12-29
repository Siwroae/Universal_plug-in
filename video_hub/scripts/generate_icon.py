"""Generate Video Hub application icon."""

from pathlib import Path

from PIL import Image, ImageDraw


def _make_frame(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = max(1, size // 16)
    draw.rounded_rectangle(
        (margin, margin, size - margin, size - margin),
        radius=max(2, size // 8),
        fill=(34, 211, 238, 255),
    )
    inner = max(2, size // 10)
    draw.rounded_rectangle(
        (margin + inner, margin + inner, size - margin - inner, size - margin - inner),
        radius=max(2, size // 12),
        fill=(11, 13, 18, 255),
    )
    cx, cy = size // 2, size // 2
    play = [
        (cx - size * 0.12, cy - size * 0.18),
        (cx - size * 0.12, cy + size * 0.18),
        (cx + size * 0.20, cy),
    ]
    draw.polygon(play, fill=(34, 211, 238, 255))
    return image


def main() -> None:
    root = Path(__file__).resolve().parent.parent / "resources"
    root.mkdir(parents=True, exist_ok=True)
    png = _make_frame(256)
    png.save(root / "app.png")
    ico_sizes = [16, 24, 32, 48, 64, 128, 256]
    png.save(root / "app.ico", sizes=[(s, s) for s in ico_sizes], format="ICO")
    print(f"wrote {root / 'app.ico'}")


if __name__ == "__main__":
    main()
