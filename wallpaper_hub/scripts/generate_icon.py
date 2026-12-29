"""Generate application icon."""

from pathlib import Path

from PIL import Image, ImageDraw


def _make_frame(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = max(1, size // 16)
    draw.rounded_rectangle(
        (margin, margin, size - margin, size - margin),
        radius=max(2, size // 8),
        fill=(126, 34, 206, 255),
    )
    m = size // 5
    draw.rounded_rectangle(
        (m, m, size - m, size - m),
        radius=max(2, size // 14),
        fill=(250, 245, 255, 255),
    )
    draw.ellipse((size * 0.55, size * 0.28, size * 0.78, size * 0.51), fill=(251, 191, 36, 255))
    draw.polygon(
        [(m + 2, size - m - 2), (size * 0.42, size * 0.48), (size * 0.58, size * 0.62), (size - m - 2, size - m - 2)],
        fill=(139, 92, 246, 255),
    )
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
