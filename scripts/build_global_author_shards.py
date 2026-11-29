"""Build GX-3 global author profile and name-search shards offline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.global_authors import (  # noqa: E402
    DEFAULT_SHARD_COUNT,
    build_author_shards,
    build_seo_bundles,
)
from atlas.publish.r2 import PublishError  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partition", type=Path, default=ROOT / "data/processed/global")
    parser.add_argument("--records", type=Path, help="default: PARTITION/author_records.parquet")
    parser.add_argument("--output", type=Path, help="default: PARTITION/author_shards")
    parser.add_argument("--shard-count", type=int, default=DEFAULT_SHARD_COUNT)
    parser.add_argument("--raw-dir", type=Path, help="optional local OpenAlex raw cache")
    parser.add_argument(
        "--enrichment",
        type=Path,
        default=ROOT / "data/interim/global_enrichment/authors.json",
        help="GX-6 enrichment JSON sidecar (used when present)",
    )
    parser.add_argument("--generated-at", help="optional fixed timestamp for reproducible builds")
    parser.add_argument(
        "--seo-only", action="store_true", help="build GX-5 from existing GX-3 shards"
    )
    parser.add_argument("--seo-output", type=Path, help="default: PARTITION/author_seo_shards")
    parser.add_argument("--suppressions", type=Path, default=ROOT / "curation/suppressions.csv")
    args = parser.parse_args(argv)
    out_dir = args.output or args.partition / "author_shards"
    records = args.records or args.partition / "author_records.parquet"
    try:
        if args.seo_only:
            seo_dir = args.seo_output or args.partition / "author_seo_shards"
            manifest = build_seo_bundles(
                records, out_dir, seo_dir, args.suppressions, generated_at=args.generated_at
            )
            total = sum(obj["bytes"] for obj in manifest["objects"].values())
            total += (seo_dir / "manifest.json").stat().st_size
            print(
                f"{manifest['author_count']:,} ranked authors, "
                f"{manifest['shard_count']:,} SEO bundles, {total:,} bytes"
            )
            return 0
        manifest = build_author_shards(
            args.partition,
            records,
            out_dir,
            shard_count=args.shard_count,
            raw_dir=args.raw_dir,
            enrichment_path=args.enrichment,
            generated_at=args.generated_at,
        )
    except (OSError, ValueError, PublishError) as exc:
        parser.exit(1, f"Build failed: {exc}\n")
    objects = manifest["objects"]
    sizes = [obj["bytes"] for path, obj in objects.items() if path.startswith("authors/")]
    total = (
        sum(obj["bytes"] for obj in objects.values()) + (out_dir / "manifest.json").stat().st_size
    )
    print(
        f"{manifest['author_count']:,} authors, {len(sizes):,} profile shards, "
        f"{len(objects) - len(sizes):,} search shards"
    )
    print(f"Bytes: {total:,} total, {max(sizes):,} max profile shard, {median(sizes):,.1f} p50")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
