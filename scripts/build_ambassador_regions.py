"""Build site/data/global/ambassador_regions.json: the regions the ambassadors page shows (AMB-1).

Source of truth: regions/_registry.yml. A region is listed when its registry status is active or
planned, the registry marks it as a templated scope, and the shared index route exists at
framework/src/[scope]/index.md. Owner rule (2026-11-25): real data only, so no proposed regions
appear here. The eligible institution count comes from
site/data/<slug>/ambassador_institutions.json.

It also writes site/data/global/ambassador_eligibility.json (amb-eligibility-v1): one slim entry per
listed region with its trusted email suffixes and institutions (id, name, type, domains, acronyms,
aliases). The front end reads this one file instead of one request per region. The per-region files
stay unchanged because the Worker bundle imports them.

Every listed region is "open_to_ambassadors" for now. "ambassadors_active" is reserved for the time
the Worker reports a verified ambassador for that region; nothing reports one yet.

Usage:
    py -3.14 scripts/build_ambassador_regions.py          # write both files
    py -3.14 scripts/build_ambassador_regions.py --check  # exit 1 if either committed file is stale
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

import yaml

from atlas.regions.atlas import templated_slugs

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "regions" / "_registry.yml"
SITE_DATA = ROOT / "site" / "data"
# The ambassadors page lists only the regions the live Worker accepts (GP-SCALE-2, GP-SCALE-4).
# worker/src/regions.generated.ts may list more regions ahead of the owner's Worker deploy, so the
# deployed list is hand-kept in worker/deployed_regions.json (HUMAN_TASKS). A region with a page
# but no deployed Worker support is not listed, so the page never invites sign-ups it refuses.
DEPLOYED_REGIONS = ROOT / "worker" / "deployed_regions.json"
OUT = SITE_DATA / "global" / "ambassador_regions.json"
ELIGIBILITY_OUT = SITE_DATA / "global" / "ambassador_eligibility.json"

SCHEMA = "amb-regions-v1"
ELIGIBILITY_SCHEMA = "amb-eligibility-v1"
# Keys kept per institution, in output order. Empty lists are omitted (front end reads them as []).
INSTITUTION_KEYS = ("id", "name", "type", "domains", "acronyms", "aliases")
ALWAYS_KEYS = ("id", "name", "type")
STATUS_OPEN = "open_to_ambassadors"
LISTED_STATUSES = ("active", "planned")
SLUG_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
AGGREGATE_SLUGS = frozenset(
    {"world", "africa", "asia", "europe", "north-america", "south-america", "oceania"}
)


def _fold(name: str) -> str:
    """Case- and accent-insensitive sort key."""
    decomposed = unicodedata.normalize("NFKD", name)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def worker_regions(path: Path = DEPLOYED_REGIONS) -> frozenset[str]:
    """Region slugs in the deployed Worker's ``regions`` list; ValueError if missing or invalid."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: cannot read deployed regions: {exc}") from exc
    regions = data.get("regions") if isinstance(data, dict) else None
    if not isinstance(regions, list) or not all(
        isinstance(slug, str) and SLUG_PATTERN.fullmatch(slug) for slug in regions
    ):
        raise ValueError(f"{path}: expected a 'regions' list of region slugs")
    aggregates = sorted(set(regions) & AGGREGATE_SLUGS)
    if aggregates:
        raise ValueError(
            f"{path}: aggregate scopes cannot be Worker ambassador regions: {', '.join(aggregates)}"
        )
    return frozenset(regions)


def build(registry: dict[str, Any], accepted: frozenset[str] | None = None) -> dict[str, Any]:
    accepted = worker_regions() if accepted is None else accepted
    # Dynamic country routes are represented by one shared Framework source directory; the
    # generated region registry is the inventory of scopes that actually receive those routes.
    page_scopes = frozenset(templated_slugs())
    framework_src = ROOT / "framework" / "src"
    shared_index = framework_src / "[scope]" / "index.md"
    regions: list[dict[str, Any]] = []
    for entry in registry.get("regions", []):
        if entry.get("kind") in {"world", "continent"}:
            raise ValueError("aggregate scopes cannot be enrolled as ambassador regions")
        slug = entry.get("slug")
        if entry.get("status") not in LISTED_STATUSES or entry.get("tier") == "root":
            continue
        if slug not in accepted:
            continue
        has_page = (slug in page_scopes and shared_index.is_file()) or (
            slug == "california" and (framework_src / slug / "index.md").is_file()
        )
        if not has_page:
            continue
        predicate = entry.get("predicate") or {}
        institutions = json.loads(
            (SITE_DATA / slug / "ambassador_institutions.json").read_text(encoding="utf-8")
        )
        regions.append(
            {
                "slug": slug,
                "name": entry["name"],
                "status": STATUS_OPEN,
                "country_codes": list(predicate.get("country_codes", [])),
                "subdivision_names": list(predicate.get("institution_region_names", [])),
                "eligible_institutions": len(institutions.get("institutions", [])),
                "page": f"./{slug}/",
            }
        )
    # Accent-folded name order, so "Côte d'Ivoire" sorts with C, before "Croatia".
    regions.sort(key=lambda r: (_fold(r["name"]), r["slug"]))
    return {
        "schema": SCHEMA,
        "source": "regions/_registry.yml (status active or planned, with a page)",
        "statuses": {
            STATUS_OPEN: (
                "Open to ambassadors: the region can have verified ambassadors; "
                "none is reported yet."
            ),
        },
        "regions": regions,
    }


def render(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def _slim_institution(inst: dict[str, Any]) -> dict[str, Any]:
    slim: dict[str, Any] = {}
    for key in INSTITUTION_KEYS:
        if key in ALWAYS_KEYS:
            slim[key] = inst.get(key)
        elif inst.get(key):
            slim[key] = inst[key]
    return slim


def build_eligibility(payload: dict[str, Any], site_data: Path = SITE_DATA) -> dict[str, Any]:
    """Slim per-region eligibility for the regions listed in the ambassador_regions payload."""
    regions: dict[str, Any] = {}
    for region in payload.get("regions", []):
        slug = region["slug"]
        path = site_data / slug / "ambassador_institutions.json"
        source = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        regions[slug] = {
            "trusted_email_suffixes": list(source.get("trusted_email_suffixes") or []),
            "institutions": [_slim_institution(inst) for inst in source.get("institutions") or []],
        }
    return {
        "schema": ELIGIBILITY_SCHEMA,
        "source": (
            "site/data/<slug>/ambassador_institutions.json "
            "for each region in ambassador_regions.json"
        ),
        "regions": regions,
    }


def render_eligibility(payload: dict[str, Any]) -> str:
    # Insertion order is kept so each institution's keys stay in the documented order.
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _stale(path: Path, text: str) -> bool:
    current = path.read_text(encoding="utf-8") if path.is_file() else ""
    return current != text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="fail when a committed file is stale")
    args = parser.parse_args(argv)
    registry = yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))
    payload = build(registry)
    outputs = {
        OUT: render(payload),
        ELIGIBILITY_OUT: render_eligibility(build_eligibility(payload)),
    }
    if args.check:
        stale = [path for path, text in outputs.items() if _stale(path, text)]
        if stale:
            for path in stale:
                print(
                    f"{path.relative_to(ROOT).as_posix()} is stale; "
                    "run scripts/build_ambassador_regions.py",
                    file=sys.stderr,
                )
            return 1
        for path in outputs:
            print(f"{path.relative_to(ROOT).as_posix()} is up to date")
        return 0
    for path, text in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
