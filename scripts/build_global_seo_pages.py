"""Build static global author pages and attach their sitemaps to the Pages site."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.global_seo import build_global_site, fetch_object  # noqa: E402
from atlas.build.seo import DEFAULT_BASE_URL  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", required=True, type=Path)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--suppressions", type=Path, default=ROOT / "curation/suppressions.csv")
    parser.add_argument("--local-shards", type=Path, help="render a local GX-5 build without R2")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

    def fetch(key: str) -> bytes:
        if args.local_shards is not None:
            return (args.local_shards / key).read_bytes()
        return fetch_object(key)

    result = build_global_site(args.site, args.suppressions, base_url=args.base_url, fetch=fetch)
    if result is not None:
        source = "local object reads" if args.local_shards is not None else "R2 GETs"
        print(f"{result['pages']:,} pages, {result['bytes']:,} bytes, {result['reads']:,} {source}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
