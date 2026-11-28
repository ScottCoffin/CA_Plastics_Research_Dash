"""Build site/data/global/ambassador_regions.json: the regions the ambassadors page shows (AMB-1).

Source of truth: regions/_registry.yml. A region is listed when its registry status is active or
planned and it has a page at framework/src/<slug>/index.md. Owner rule (2026-11-25): real data only,
so no proposed regions appear here. The eligible institution count comes from
site/data/<slug>/ambassador_institutions.json.

Every listed region is "open_to_ambassadors" for now. "ambassadors_active" is reserved for the time
the Worker reports a verified ambassador for that region; nothing reports one yet.

Usage:
    py -3.14 scripts/build_ambassador_regions.py          # write the file
    py -3.14 scripts/build_ambassador_regions.py --check  # exit 1 if the committed file is stale
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "regions" / "_registry.yml"
SITE_DATA = ROOT / "site" / "data"
FRAMEWORK_SRC = ROOT / "framework" / "src"
# The ambassadors page lists only the regions the live Worker accepts (GP-SCALE-2, GP-SCALE-4).
# worker/src/regions.generated.ts may list more regions ahead of the owner's Worker deploy, so the
# deployed list is hand-kept in worker/deployed_regions.json (HUMAN_TASKS). A region with a page
# but no deployed Worker support is not listed, so the page never invites sign-ups it refuses.
DEPLOYED_REGIONS = ROOT / "worker" / "deployed_regions.json"
OUT = SITE_DATA / "global" / "ambassador_regions.json"

SCHEMA = "amb-regions-v1"
STATUS_OPEN = "open_to_ambassadors"
LISTED_STATUSES = ("active", "planned")
SLUG_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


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
    return frozenset(regions)


def build(registry: dict[str, Any], accepted: frozenset[str] | None = None) -> dict[str, Any]:
    accepted = worker_regions() if accepted is None else accepted
    regions: list[dict[str, Any]] = []
    for entry in registry.get("regions", []):
        slug = entry.get("slug")
        if entry.get("status") not in LISTED_STATUSES or entry.get("tier") == "root":
            continue
        if slug not in accepted:
            continue
        if not (FRAMEWORK_SRC / slug / "index.md").is_file():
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
    regions.sort(key=lambda r: r["name"])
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--check", action="store_true", help="fail when the committed file is stale"
    )
    args = parser.parse_args(argv)
    registry = yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))
    text = render(build(registry))
    if args.check:
        current = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
        if current != text:
            print(
                f"{OUT.relative_to(ROOT).as_posix()} is stale; "
                "run scripts/build_ambassador_regions.py",
                file=sys.stderr,
            )
            return 1
        print(f"{OUT.relative_to(ROOT).as_posix()} is up to date")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
