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
    parser.add_argument("--scope", choices=[*SCOPE_NAMES, "all"], action="append", required=True)
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("--out", type=Path, help="write <out>/<slug>/region.json")
    output.add_argument(
        "--site", action="store_true", help="write site/data/global/scopes/<slug>.json"
    )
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
    scope_names = list(dict.fromkeys(args.scope))
    selected = payloads if "all" in scope_names else {name: payloads[name] for name in scope_names}
    out_dir = ROOT / "site/data/global/scopes" if args.site else args.out
    return write_scope_payloads(selected, out_dir, check=args.check, flat=args.site)


if __name__ == "__main__":
    raise SystemExit(main())
