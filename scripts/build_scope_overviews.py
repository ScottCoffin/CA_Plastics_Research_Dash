#!/usr/bin/env python3
"""Build aggregate World and continent overview ``region.json`` files."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.scope_overviews import SCOPE_NAMES, build_scope_payloads, write_scope_payloads  # noqa: E402

COUNTRIES = ROOT / "site" / "data" / "global" / "countries.json"
EXPLORE = ROOT / "site" / "data" / "global" / "explore.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=[*SCOPE_NAMES, "all"], required=True)
    parser.add_argument("--out", type=Path, required=True, help="output root directory")
    parser.add_argument("--partition-dir", type=Path, default=ROOT / "data/processed/global")
    parser.add_argument("--check", action="store_true", help="verify existing files are current")
    args = parser.parse_args(argv)
    if not COUNTRIES.is_file():
        parser.error(f"missing {COUNTRIES}")
    try:
        payloads = build_scope_payloads(args.partition_dir, COUNTRIES, names_path=EXPLORE)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    selected = payloads if args.scope == "all" else {args.scope: payloads[args.scope]}
    return write_scope_payloads(selected, args.out, check=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
