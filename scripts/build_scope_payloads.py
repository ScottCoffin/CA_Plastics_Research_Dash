"""Build the paged Authors and Institutions payloads for existing region exports.

Usage:
    py -3.14 scripts/build_scope_payloads.py --region china
    py -3.14 scripts/build_scope_payloads.py --region china --region kenya --check
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.scope_payloads import (  # noqa: E402
    build_scope_payloads,
    region_directory,
    sync_scope_payloads,
)


def build_one(slug: str, check: bool, output: Path | None) -> int:
    try:
        folder = region_directory(ROOT, slug)
        files = build_scope_payloads(folder, slug)
        changes = sync_scope_payloads(output or folder / "views", files, check=check)
    except (OSError, ValueError, KeyError) as error:
        print(f"{slug}: {error}", file=sys.stderr)
        return 1

    if check and changes:
        print(f"{slug}: {len(changes)} missing, changed or stale files (first: {changes[0]})")
        return 1
    print(f"{slug}: {len(files)} view files, {len(changes)} updated")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--region", action="append", required=True, help="region slug (repeatable)")
    parser.add_argument("--check", action="store_true", help="compare without writing")
    parser.add_argument(
        "--output", type=Path, help="write views here instead of into the export (one region only)"
    )
    args = parser.parse_args(argv)
    slugs = list(dict.fromkeys(args.region))
    if args.output and len(slugs) > 1:
        parser.error("--output takes a single --region")
    # Every region is built even when one fails, so one bad export does not hide the others.
    return max(build_one(slug, args.check, args.output) for slug in slugs)


if __name__ == "__main__":
    raise SystemExit(main())
