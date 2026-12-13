from __future__ import annotations

from PIL import Image

from scripts.build_social_card import MAX_BYTES, OUTPUT, SIZE, build


def test_social_card_dimensions_and_size_check() -> None:
    build(check=True)
    with Image.open(OUTPUT) as image:
        assert image.size == SIZE
    assert OUTPUT.stat().st_size <= MAX_BYTES
