"""Write each region's funding_works.json from existing exports (FUNDING-PARITY slice 3).

Region exports write ``funding_works.json`` themselves when
``data/processed/global/work_funders.parquet`` exists. This script backfills the file for regions
already exported, without rebuilding (and republishing) their other files: it joins the region's
``index.json`` works with the funder mentions and reuses the export's own payload builder, so the
output matches a full rebuild.

    py -3.14 scripts/build_funding_works.py                 # every region with an index.json
    py -3.14 scripts/build_funding_works.py --region norway # one region
    py -3.14 scripts/build_funding_works.py --check         # report only, write nothing
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.region_export import (  # noqa: E402
    FUNDING_WORKS_BUDGET_BYTES,
    FUNDING_WORKS_FILE,
    _funding_works_payload,
    encode,
)
from atlas.ingest.global_partition import WORK_FUNDERS_FILE  # noqa: E402

DEFAULT_GLOBAL = ROOT / "data" / "processed" / "global"
DEFAULT_SITE_DATA = ROOT / "site" / "data"
# California keeps its award records; its works are not in the global partition.
SKIP = frozenset({"california", "global"})


def region_folders(site_data: Path, only: list[str]) -> list[Path]:
    folders = [site_data / slug for slug in only] if only else sorted(site_data.iterdir())
    return [f for f in folders if f.name not in SKIP and (f / "index.json").is_file()]


def build(folder: Path, work_funders: list[dict], generated_at: str) -> dict | None:
    index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    works = [w for w in index.get("works", []) if isinstance(w, dict) and w.get("work_id")]
    return _funding_works_payload(folder.name, generated_at, works, work_funders)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--global-data", type=Path, default=DEFAULT_GLOBAL)
    parser.add_argument("--site-data", type=Path, default=DEFAULT_SITE_DATA)
    parser.add_argument("--region", action="append", default=[])
    parser.add_argument("--check", action="store_true", help="report sizes; write nothing")
    args = parser.parse_args(argv)
    source = args.global_data / WORK_FUNDERS_FILE
    if not source.is_file():
        print(f"missing {source}; run scripts/partition_global.py first")
        return 1
    work_funders = pq.read_table(source).to_pylist()
    generated_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    total = over = written = 0
    for folder in region_folders(args.site_data, args.region):
        payload = build(folder, work_funders, generated_at)
        if payload is None:
            continue
        data = encode(payload)
        total += len(data)
        if len(data) > FUNDING_WORKS_BUDGET_BYTES:
            over += 1
            print(f"WARN {folder.name}: {len(data)} bytes > {FUNDING_WORKS_BUDGET_BYTES}")
        target = folder / FUNDING_WORKS_FILE
        old = target.read_bytes() if target.is_file() else None
        # Keep the old file when only generated_at would change, so republishing writes nothing.
        if old is not None:
            previous = json.loads(old)
            if {**previous, "generated_at": ""} == {**payload, "generated_at": ""}:
                continue
        if not args.check:
            target.write_bytes(data)
        written += 1
    verb = "would write" if args.check else "wrote"
    print(f"funding_works: {verb} {written} file(s); {total} bytes in all; {over} over budget")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
