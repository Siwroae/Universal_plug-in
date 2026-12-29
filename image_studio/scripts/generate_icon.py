"""Generate application icon for Image Studio."""

from pathlib import Path

from PIL import Image, ImageDraw


def _make_frame(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    margin = max(1, size // 16)
    draw.rounded_rectangle(
        (margin, margin, size - margin, size - margin),
        radius=max(2, size // 8),
        fill=(13, 148, 136, 255),  # teal
    )

    pad = size // 5
    # small square
    small = pad + size // 10
    draw.rounded_rectangle(
        (pad, pad + size // 10, small + size // 6, small + size // 6),
        radius=max(1, size // 32),
        fill=(204, 251, 241, 255),
    )
    # large square (upscaled)
    draw.rounded_rectangle(
        (size // 2 - size // 20, size // 2 - size // 10, size - pad, size - pad),
        radius=max(2, size // 20),
        fill=(255, 255, 255, 255),
    )
    # arrow hint
    ax = size // 2 - size // 16
    ay = size // 2
    draw.polygon(
        [
            (ax, ay - size // 20),
            (ax + size // 8, ay),
            (ax, ay + size // 20),
        ],
        fill=(45, 212, 191, 255),
    )
    return image


def generate_icon(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = [_make_frame(size) for size in sizes]

    png_path = output_dir / "app.png"
    images[-1].save(png_path, format="PNG")

    ico_path = output_dir / "app.ico"
    images[-1].save(ico_path, format="ICO", sizes=[(s, s) for s in sizes])

    if ico_path.stat().st_size < 1000:
        raise RuntimeError(f"Generated icon looks invalid: {ico_path}")

    print(f"Icon generated: {ico_path} ({ico_path.stat().st_size} bytes)")


if __name__ == "__main__":
    generate_icon(Path(__file__).resolve().parent.parent / "resources")
