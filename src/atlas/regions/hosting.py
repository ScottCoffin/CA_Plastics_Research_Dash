"""The GP-SCALE-3 rule for hosting an Atlas region's data."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

HostingTier = Literal["pages", "r2"]
PAGES_LIMIT = 25_000_000
BULKY_FILE_LIMIT = 1_000_000
# The Git budget guard uses this only for R2 regions. Scoped shards stay with their data host.
BULKY_FOLDERS = frozenset({"authors", "institution_works", "work_text", "views"})
PILOTS = frozenset(
    {
        "barbados",
        "belgium",
        "bhutan",
        "fiji",
        "iceland",
        "kenya",
        "laos",
        "norway",
        "palau",
        "seychelles",
        "south-sudan",
        "thailand",
    }
)
# Only pilots that cross the threshold need a receipt. Clean deploy checkouts lack their bulk files.
HOSTING_SIZES = Path("src/atlas/regions/hosting_sizes.json")
PayloadSize = tuple[int, int]  # total bytes, largest file in bytes


def measure_sizes(sizes: Iterable[int]) -> PayloadSize:
    total = largest = 0
    for size in sizes:
        total += size
        largest = max(largest, size)
    return total, largest


def measure_payload(folder: Path) -> PayloadSize:
    return measure_sizes(path.stat().st_size for path in folder.rglob("*") if path.is_file())


def hosting_tier(slug: str, size: PayloadSize = (0, 0)) -> HostingTier:
    if slug == "california":
        return "pages"
    return "r2" if slug not in PILOTS or max(size) > PAGES_LIMIT else "pages"


def hosting_sizes(root: Path) -> dict[str, PayloadSize]:
    path = root / HOSTING_SIZES
    if not path.is_file():
        return {}
    raw = json.loads(path.read_bytes())
    if not isinstance(raw, dict) or any(
        slug not in PILOTS
        or not isinstance(size, list)
        or len(size) != 2
        or any(type(value) is not int or value < 0 for value in size)
        or size[1] > size[0]
        or hosting_tier(slug, (size[0], size[1])) != "r2"
        for slug, size in raw.items()
    ):
        raise ValueError(f"Invalid pilot payload sizes in {path}")
    return {slug: (size[0], size[1]) for slug, size in raw.items()}
