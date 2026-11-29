"""Check the raw and gzip budgets for the first Authors and Institutions data."""

from __future__ import annotations

import argparse
import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.scope_payloads import SUMMARY_LIMIT, VIEWS, region_directory  # noqa: E402

RAW_LIMIT = 2_000_000
GZIP_LIMIT = 500_000


def payload_size(paths: list[Path]) -> tuple[int, int]:
    """Sum raw and gzip bytes, where each HTTP object compresses independently."""
    raw = compressed = 0
    for path in paths:
        body = path.read_bytes()
        raw += len(body)
        compressed += len(gzip.compress(body, mtime=0))
    return raw, compressed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", action="append", required=True, help="region slug (repeatable)")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--views-root", type=Path, help="prefer staged views at <dir>/<slug>")
    args = parser.parse_args(argv)
    failed = False
    for slug in dict.fromkeys(args.region):
        try:
            region = region_directory(args.root, slug)
            views = region / "views"
            if args.views_root is not None and (args.views_root / slug).is_dir():
                views = args.views_root / slug
            legacy = [region / "index.json", region / "institutions.json"]
            old = payload_size(legacy) if all(path.is_file() for path in legacy) else None
            for view in VIEWS:
                summary = views / f"{view}_summary.json"
                paths = [summary, views / f"{view}_pages/1.json", views / f"{view}_index.json"]
                raw, compressed = payload_size(paths)
                over = (
                    raw > RAW_LIMIT
                    or compressed > GZIP_LIMIT
                    or summary.stat().st_size > SUMMARY_LIMIT
                )
                failed |= over
                verdict = "FAIL" if over else "PASS"
                old_raw, old_gzip = (f"{value:,} -> " for value in old) if old else ("", "")
                print(
                    f"{slug} {view}: {old_raw}{raw:,} raw bytes, "
                    f"{old_gzip}{compressed:,} gzip bytes ({verdict})"
                )
        except (OSError, ValueError) as error:
            print(f"{slug}: {error}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
