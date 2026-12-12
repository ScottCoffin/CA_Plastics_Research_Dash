"""Check raw and gzip budgets for the first data in region scope views."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.scope_budget import (  # noqa: E402
    VIEWS,
    check_region,
    measure,
    result_dict,
)
from atlas.regions.atlas import atlas_regions  # noqa: E402
from atlas.regions.registry import load_registry  # noqa: E402


def region_directory(root: Path, slug: str) -> Path:
    """Resolve a country data directory without importing the Worker A view builder."""
    registry = root / "regions/_registry.yml"
    if registry.is_file():
        try:
            region = load_registry(registry).get(slug)
        except KeyError:
            pass
        else:
            if region.site_data_dir:
                return root / region.site_data_dir
    return root / "site/data" / slug


def committed_slugs(root: Path) -> list[str]:
    """Return Pages region slugs with tracked Authors summaries."""
    output = subprocess.run(
        ["git", "ls-files", "site/data/*/views/authors_summary.json"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    pages = (
        {region.slug for region in atlas_regions(root) if region.hosting_tier == "pages"}
        if (root / "regions/_registry.yml").is_file()
        else None
    )
    return list(
        dict.fromkeys(
            Path(line).parts[2]
            for line in output.splitlines()
            if line and (pages is None or Path(line).parts[2] in pages)
        )
    )


def selected_slugs(args: argparse.Namespace) -> list[str]:
    if args.region:
        return list(dict.fromkeys(args.region))
    if args.committed:
        return committed_slugs(args.root)
    return [
        region.slug
        for region in atlas_regions(args.root)
        if (region_directory(args.root, region.slug) / "views").is_dir()
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--region", action="append", help="region slug (repeatable)")
    modes.add_argument("--committed", action="store_true", help="tracked Authors scope summaries")
    modes.add_argument("--scope", action="append", help="aggregate scope slug (repeatable)")
    modes.add_argument("--all", action="store_true", help="all available or aggregate scopes")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--views-root", type=Path, help="prefer staged views at <dir>/<slug>")
    parser.add_argument("--require-evidence", action="store_true")
    parser.add_argument("--json", type=Path, metavar="OUT", help="write result list as JSON")
    args = parser.parse_args(argv)

    report: list[dict[str, object]] = []
    failed = False
    try:
        aggregate = args.views_root is not None and (args.scope is not None or args.all)
        slugs = list(dict.fromkeys(args.scope)) if args.scope else selected_slugs(args)
        if aggregate and args.all:
            slugs = [
                "world",
                "africa",
                "asia",
                "europe",
                "north-america",
                "south-america",
                "oceania",
            ]
        for slug in slugs:
            region = args.views_root / slug if aggregate else region_directory(args.root, slug)
            if aggregate:
                views = region / "views"
            else:
                # Country mode keeps the pre-slice-4 layout: <views-root>/<slug> holds views.
                views = args.views_root / slug if args.views_root is not None else None
                if views is not None and not views.is_dir():
                    views = None
            legacy = [region / "index.json", region / "institutions.json"]
            old = measure(legacy) if all(path.is_file() for path in legacy) else None
            results = check_region(
                region,
                slug,
                views_dir=views,
                require_evidence=args.require_evidence,
                aggregate=aggregate,
                registry_path=(args.views_root / "regions.json") if aggregate else None,
            )
            old_raw, old_gzip = (f"{value:,} -> " for value in old) if old else ("", "")
            for result in results:
                report.append(result_dict(slug, result))
                failed |= result.status == "fail"
                verdict = result.status.upper()
                if result.status == "legacy":
                    print(f"{slug} {result.view}: legacy ({result.reason})")
                else:
                    raw_from, gzip_from = (old_raw, old_gzip) if result.view in VIEWS else ("", "")
                    print(
                        f"{slug} {result.view}: {raw_from}{result.raw:,} raw bytes, "
                        f"{gzip_from}{result.gzip:,} gzip bytes ({verdict})"
                    )
                    if result.reason:
                        print(f"  {result.reason}")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        failed = True

    if args.json is not None:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
