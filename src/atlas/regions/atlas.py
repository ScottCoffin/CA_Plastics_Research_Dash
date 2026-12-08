"""Atlas regions: which registry regions get an atlas folder and templated pages (GP-SCALE-1).

A region is an atlas region when it is not the root, not retired, has a ``site_data_dir`` and that
folder holds its export. California keeps its own hand-written pages; every other atlas region
uses the shared ``framework/src/[scope]`` pages enumerated by Framework ``dynamicPaths``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from atlas.regions.hosting import (
    PILOTS,
    HostingTier,
    hosting_sizes,
    hosting_tier,
    measure_payload,
)
from atlas.regions.registry import REPO_ROOT, load_registry

REGISTRY_RELPATH = Path("regions") / "_registry.yml"
ROUTES_RELPATH = Path("framework") / "region_templates" / "routes.json"
UNTEMPLATED_SLUGS = frozenset({"california"})
# Letters (any script), spaces, hyphen, apostrophe, period, parentheses: safe in HTML, YAML, URLs.
NAME_PUNCTUATION = frozenset(" -'.()")


@dataclass(frozen=True)
class AtlasRegion:
    slug: str
    name: str
    templated: bool
    hosting_tier: HostingTier = "pages"


def valid_region_name(name: str) -> bool:
    """True when every character is a letter, a space, or one of ``-'.()``."""
    return all(ch.isalpha() or ch in NAME_PUNCTUATION for ch in name)


def atlas_regions(root: Path = REPO_ROOT) -> tuple[AtlasRegion, ...]:
    """Atlas regions in registry order; raises ValueError for an unsafe templated region name."""
    registry = load_registry(root / REGISTRY_RELPATH)
    recorded = hosting_sizes(root)
    found: list[AtlasRegion] = []
    for region in registry.regions:
        if region.tier == "root" or region.status == "retired" or region.site_data_dir is None:
            continue
        folder = root / region.site_data_dir
        size = recorded.get(region.slug)
        # The batch always writes abstracts.json. A clean R2 checkout omits work_text/, so
        # its retained files alone cannot tell us whether a migrated pilot fits on Pages again.
        if region.slug in PILOTS and (
            size is None or (folder / "work_text/abstracts.json").is_file()
        ):
            size = measure_payload(folder)
        tier = hosting_tier(region.slug, size or (0, 0))
        # R2 regions retain the small overview metadata even when index.json is R2-only.
        if not (folder / "index.json").is_file() and not (
            tier == "r2" and (folder / "region.json").is_file()
        ):
            continue
        templated = region.slug not in UNTEMPLATED_SLUGS
        if templated and not valid_region_name(region.name):
            raise ValueError(
                f"region {region.slug!r} name {region.name!r} may only contain letters, spaces, "
                "hyphens, apostrophes, periods and parentheses"
            )
        found.append(AtlasRegion(region.slug, region.name, templated, tier))
    return tuple(found)


def templated_slugs(root: Path = REPO_ROOT) -> tuple[str, ...]:
    """Slugs of the atlas regions whose pages are rendered from the region templates."""
    return tuple(region.slug for region in atlas_regions(root) if region.templated)


def region_routes(root: Path = REPO_ROOT) -> tuple[tuple[str, str], ...]:
    """(label, route) pairs for the templated region pages, in menu order."""
    raw = json.loads((root / ROUTES_RELPATH).read_text(encoding="utf-8"))
    routes: list[tuple[str, str]] = []
    for entry in raw:
        if not (
            isinstance(entry, list) and len(entry) == 2 and all(isinstance(v, str) for v in entry)
        ):
            raise ValueError(f"{ROUTES_RELPATH.as_posix()}: each route must be [label, route]")
        routes.append((entry[0], entry[1]))
    return tuple(routes)
