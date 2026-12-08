#!/usr/bin/env python3
"""Write site/data/global/flow.json: the whole-corpus screening flow for the About page.

Counts come from the local global raw store and partition (ignored by git), so this runs on the
owner machine, not in CI. ``--check`` exits 1 when the committed file differs from a fresh build
(``generated_at`` is ignored) or is missing.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.global_flow import (  # noqa: E402
    DEFAULT_PARTITION_DIR,
    DEFAULT_RAW_DIR,
    build_flow,
    comparable,
    encode,
)

OUTPUT = ROOT / "site" / "data" / "global" / "flow.json"
WORLD = ROOT / "site" / "data" / "global" / "scopes" / "world.json"


def _world_total(path: Path) -> int | None:
    if not path.is_file():
        return None
    return int(json.loads(path.read_text(encoding="utf-8"))["stats"]["works_total"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=ROOT / DEFAULT_RAW_DIR)
    parser.add_argument("--partition-dir", type=Path, default=ROOT / DEFAULT_PARTITION_DIR)
    parser.add_argument("--world", type=Path, default=WORLD, help="published World scope JSON")
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true", help="fail if the committed file is stale")
    args = parser.parse_args(argv)
    try:
        payload = build_flow(args.raw_dir, args.partition_dir, world_total=_world_total(args.world))
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if args.check:
        try:
            committed = json.loads(args.out.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"FAIL: {args.out} unreadable: {exc}")
            return 1
        if comparable(committed) != comparable(payload):
            print(f"FAIL: {args.out} is stale; run scripts/build_global_flow.py")
            return 1
        print(f"PASS: {args.out} is current ({len(payload['steps'])} steps)")
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    temp = args.out.with_suffix(args.out.suffix + ".tmp")
    temp.write_bytes(encode(payload))
    os.replace(temp, args.out)
    for step in payload["steps"]:
        print(f"{step['id']}: {step['value']:,}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
