"""Build the data and generated pages for one or more registry regions (GP-SCALE-2).

Per region: build_region_export, build_region_pages, build_topics_json, build_network and
build_ambassador_data (offline; domains come from the cache), then build_scope_payloads.
Then build_region_routes and
build_region_profiles once, build_search_index per region (it reads the generated region pages),
build_groups and build_ambassador_regions (offered regions and their eligibility file). Each region
prints its works, total bytes, largest file and KB per work (``--report`` writes them as JSON).
Needs the ignored global partition and raw pages (MEMORY GP-5).

Usage:
    py -3.14 scripts/build_region_batch.py --region norway
    py -3.14 scripts/build_region_batch.py --region norway --region belgium --check
    py -3.14 scripts/build_region_batch.py --region norway --report scratch/regions.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.regions.atlas import atlas_regions  # noqa: E402
from atlas.regions.registry import load_registry  # noqa: E402


def selected_slugs(payload: Any, exported_slugs: list[str]) -> list[str]:
    """Resolve an affected file payload, including full-rebuild fallback."""
    if isinstance(payload, dict) and payload.get("full_rebuild") is True:
        return list(exported_slugs)
    slugs = payload.get("slugs") if isinstance(payload, dict) else payload
    if not isinstance(slugs, list) or not all(isinstance(slug, str) for slug in slugs):
        raise ValueError("regions file must contain a list of slugs")
    return slugs


def write_region_report(path: Path | None, rows: list[dict[str, Any]]) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8", newline="\n")


def measure_region_data(data_dir: Path, slug: str) -> dict[str, Any]:
    """Return work and on-disk byte counts for one region data folder."""
    index = json.loads((data_dir / "index.json").read_text(encoding="utf-8"))
    works = len(index.get("works") or [])
    files = [path for path in data_dir.rglob("*") if path.is_file()]
    total_bytes = sum(path.stat().st_size for path in files)
    largest_file_bytes = max((path.stat().st_size for path in files), default=0)
    return {
        "slug": slug,
        "works": works,
        "total_bytes": total_bytes,
        "largest_file_bytes": largest_file_bytes,
        "kb_per_work": total_bytes / works / 1024 if works else None,
    }


def _run(command: list[str], check: bool) -> bool:
    full_command = [sys.executable, *command]
    if check:
        full_command.append("--check")
    # UTF-8 output: names such as "Sveučilište" or "Đakovo" must print on a Windows console too.
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run(full_command, cwd=ROOT, check=False, env=env)
    if result.returncode:
        print(
            f"ERROR: stopped after failure (exit {result.returncode}): {' '.join(full_command)}",
            file=sys.stderr,
        )
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--region", action="append", help="region slug (repeatable)")
    selection.add_argument(
        "--regions-file",
        type=Path,
        help="affected.json (or JSON list) containing the selected region slugs",
    )
    parser.add_argument("--check", action="store_true", help="check rather than write outputs")
    parser.add_argument("--report", type=Path, help="write the size table as JSON")
    args = parser.parse_args(argv)

    selected = args.region
    if args.regions_file:
        try:
            payload = json.loads(args.regions_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            print(f"ERROR: cannot read selected regions: {error}", file=sys.stderr)
            return 2
        try:
            selected = selected_slugs(payload, [region.slug for region in atlas_regions()])
        except ValueError as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2

    if args.regions_file and not selected:
        write_region_report(args.report, [])
        print("No affected regions; regional build skipped.")
        return 0

    registry = load_registry()
    regions = []
    for slug in selected:
        try:
            regions.append(registry.get(slug))
        except KeyError:
            print(f"ERROR: unknown region {slug!r}", file=sys.stderr)
            return 2

    # 1. Data per region. index.json from the export is what makes a region an atlas region.
    for offset in range(0, len(regions), 25):
        for region in regions[offset : offset + 25]:
            slug = region.slug
            for step in (
                ["scripts/build_region_export.py", "--region", slug],
                ["scripts/build_region_pages.py", "--slug", slug],
                ["scripts/build_topics_json.py", "--region", slug],
                ["scripts/build_network.py", "--region", slug],
                ["scripts/build_ambassador_data.py", "--slug", slug],
                ["scripts/build_scope_payloads.py", "--region", slug],
            ):
                if not _run(step, args.check):
                    return 1
    # 2. Pages: the search index reads the generated region pages (glossary terms), so routes come
    #    first; a new country's search index would otherwise miss them.
    for step in (["scripts/build_region_routes.py"], ["scripts/build_region_profiles.py"]):
        if not _run(step, args.check):
            return 1
    rows = []
    for region in regions:
        slug = region.slug
        if not _run(["scripts/build_search_index.py", "--region", slug], args.check):
            return 1
        try:
            row = measure_region_data(ROOT / (region.site_data_dir or f"site/data/{slug}"), slug)
        except (OSError, json.JSONDecodeError) as error:
            print(f"ERROR: cannot measure {slug}: {error}", file=sys.stderr)
            return 1
        rows.append(row)
        kb_per_work = f"{row['kb_per_work']:.2f}" if row["kb_per_work"] is not None else "n/a"
        print(
            f"{slug}: {row['works']} works, {row['total_bytes']} bytes total, "
            f"{row['largest_file_bytes']} bytes largest, {kb_per_work} KB/work"
        )
    # 3. Global files that list regions (the ambassador eligibility file reads each region's
    #    ambassador_institutions.json, so it follows build_ambassador_data).
    # R2-tier bulky files stay off Git: refresh the ignore list for any new region or file.
    for step in (
        ["scripts/build_groups.py"],
        ["scripts/build_ambassador_regions.py"],
        ["scripts/write_r2_gitignore.py"],
    ):
        if not _run(step, args.check):
            return 1

    if args.report:
        write_region_report(args.report, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
