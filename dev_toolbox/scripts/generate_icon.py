"""Generate the toolbox window icon."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


NAVY = (18, 38, 58, 255)
AMBER = (232, 163, 23, 255)
INK = (18, 38, 58, 255)


def _make_frame(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = max(1, size // 16)
    draw.rounded_rectangle(
        (margin, margin, size - margin, size - margin),
        radius=max(4, size // 6),
        fill=NAVY,
    )
    try:
        font = ImageFont.truetype("arialbd.ttf", max(10, int(size * 0.46)))
    except OSError:
        font = ImageFont.load_default()
    text = "{}"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (size - tw) / 2 - bbox[0]
    y = (size - th) / 2 - bbox[1] - size * 0.04
    draw.text((x, y), text, font=font, fill=AMBER)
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
