#!/usr/bin/env python3
"""Select regions affected by a global change set, or save pre-partition membership."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.regions.affected import affected_from_files  # noqa: E402


def save_before_membership(source: Path, destination: Path) -> None:
    """Copy the parent partition membership, with a cold-runner recovery hint."""
    if not source.is_file():
        raise FileNotFoundError(
            f"prior work_regions membership is missing at {source}; "
            "run restore_parent and partition_before first"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--changes", type=Path)
    parser.add_argument("--before", type=Path)
    parser.add_argument("--after", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--save-before", type=Path, metavar="DEST")
    parser.add_argument("--before-metrics", type=Path)
    parser.add_argument("--after-metrics", type=Path)
    args = parser.parse_args(argv)
    if args.save_before:
        source = ROOT / "data/processed/global/work_regions.parquet"
        try:
            save_before_membership(source, args.save_before)
            if args.before_metrics:
                save_before_membership(
                    ROOT / "data/interim/region_author_metrics.json", args.before_metrics
                )
        except OSError as error:
            print(f"Cannot save before-membership: {error}", file=sys.stderr)
            return 1
        return 0
    if not all((args.changes, args.before, args.after, args.out)):
        parser.error("--changes, --before, --after and --out are required for selection")
    try:
        result, unknown = affected_from_files(
            args.changes,
            args.before,
            args.after,
            root=ROOT,
            before_metrics=args.before_metrics,
            after_metrics=args.after_metrics,
        )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Affected-region selection failed: {error}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if unknown:
        print("Unknown country region_code(s): " + ", ".join(unknown), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
