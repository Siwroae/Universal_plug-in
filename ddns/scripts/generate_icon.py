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
        fill=(37, 99, 235, 255),
    )

    inner = max(4, size // 4)
    draw.ellipse(
        (
            size // 2 - inner // 2,
            size // 2 - inner // 2,
            size // 2 + inner // 2,
            size // 2 + inner // 2,
        ),
        fill=(255, 255, 255, 255),
    )

    cx, cy = size // 2, size // 2
    draw.polygon(
        [
            (cx - inner // 3, cy - inner // 4),
            (cx + inner // 3, cy - inner // 4),
            (cx, cy + inner // 3),
        ],
        fill=(37, 99, 235, 255),
    )
    return image


def generate_icon(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = [_make_frame(size) for size in sizes]

    png_path = output_dir / "app.png"
    images[-1].save(png_path, format="PNG")

    # Pillow's append_images ICO path often produces a tiny/invalid file.
    # Saving from the largest frame with an explicit sizes list is reliable on Windows.
    ico_path = output_dir / "app.ico"
    images[-1].save(ico_path, format="ICO", sizes=[(s, s) for s in sizes])

    if ico_path.stat().st_size < 1000:
        raise RuntimeError(f"Generated icon looks invalid: {ico_path} ({ico_path.stat().st_size} bytes)")

    print(f"Icon generated: {ico_path} ({ico_path.stat().st_size} bytes)")


if __name__ == "__main__":
    generate_icon(Path(__file__).resolve().parent.parent / "resources")
