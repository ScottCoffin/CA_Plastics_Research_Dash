"""Build the paged Authors and Institutions payloads for an existing region export."""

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    parser.add_argument("--check", action="store_true", help="compare without writing")
    parser.add_argument("--output", type=Path, help="write views here instead of into the export")
    args = parser.parse_args(argv)

    try:
        folder = region_directory(ROOT, args.region)
        files = build_scope_payloads(folder, args.region)
        changes = sync_scope_payloads(args.output or folder / "views", files, check=args.check)
    except (OSError, ValueError, KeyError) as error:
        print(f"{args.region}: {error}", file=sys.stderr)
        return 1

    if args.check and changes:
        print(
            f"{args.region}: {len(changes)} missing, changed or stale files (first: {changes[0]})"
        )
        return 1
    print(f"{args.region}: {len(files)} view files, {len(changes)} updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
