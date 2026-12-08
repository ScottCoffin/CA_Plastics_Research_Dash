#!/usr/bin/env python3
"""Compare two build trees after removing the contracted run stamps."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.publish.global_parity import compare_trees  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--after", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        summary, unexplained = compare_trees(args.before, args.after, args.out)
    except (OSError, ValueError) as error:
        print(f"Parity comparison failed: {error}", file=sys.stderr)
        return 1
    counts = summary["counts"]
    print(
        "Parity: "
        + ", ".join(
            f"{name}={counts[name]}"
            for name in ("added", "removed", "changed", "stamp_only", "omitted")
        )
        + f"; report: {args.out}"
    )
    return int(bool(unexplained))


if __name__ == "__main__":
    raise SystemExit(main())
