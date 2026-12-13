"""Build the 1200x630 link preview image from the site logo."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "site/assets/landing/logo_motion_poster.webp"
OUTPUT = ROOT / "site/assets/social_card.jpg"
FONT = ROOT / "site/assets/fonts/SchibstedGrotesk-Variable-latin.woff2"
SIZE = (1200, 630)
MAX_BYTES = 250 * 1024


def _font(size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT), size)
    font.set_variation_by_axes([weight])
    return font


def build(*, check: bool = False) -> None:
    if check:
        with Image.open(OUTPUT) as image:
            if image.size != SIZE:
                raise SystemExit(f"social card dimensions are {image.size}, expected {SIZE}")
        size = OUTPUT.stat().st_size
        if size > MAX_BYTES:
            raise SystemExit(f"social card is {size} bytes, limit is {MAX_BYTES}")
        print(f"social card OK: {SIZE[0]}x{SIZE[1]}, {size} bytes")
        return
    card = Image.new("RGB", SIZE, "#000000")
    with Image.open(SOURCE) as original:
        picture = original.convert("RGB")
    # The lower part repeats the name, which this card sets in text.
    picture = picture.crop((0, 0, picture.width, round(picture.height * 0.71)))
    height = 530
    picture = picture.resize(
        (round(picture.width * height / picture.height), height), Image.Resampling.LANCZOS
    )
    card.paste(picture, (SIZE[0] - picture.width - 10, 50))
    draw = ImageDraw.Draw(card)
    draw.text((56, 196), "PLASTIVERSE", font=_font(58, 700), fill="#f7f9fc")
    draw.text((56, 258), "LIVE", font=_font(58, 700), fill="#ff6b61")
    for row, line in enumerate(("A living evidence map", "of plastics research,", "worldwide.")):
        draw.text((58, 350 + row * 38), line, font=_font(29, 400), fill="#d8e2ec")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    card.save(OUTPUT, format="JPEG", quality=90, optimize=True, progressive=False)
    build(check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check only dimensions and size")
    build(check=parser.parse_args().check)
