"""Build GX-3 global author profile and name-search shards offline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.global_authors import DEFAULT_SHARD_COUNT, build_author_shards  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partition", type=Path, default=ROOT / "data/processed/global")
    parser.add_argument("--records", type=Path, help="default: PARTITION/author_records.parquet")
    parser.add_argument("--output", type=Path, help="default: PARTITION/author_shards")
    parser.add_argument("--shard-count", type=int, default=DEFAULT_SHARD_COUNT)
    parser.add_argument("--raw-dir", type=Path, help="optional local OpenAlex raw cache")
    parser.add_argument("--generated-at", help="optional fixed timestamp for reproducible builds")
    args = parser.parse_args(argv)
    out_dir = args.output or args.partition / "author_shards"
    try:
        manifest = build_author_shards(
            args.partition,
            args.records or args.partition / "author_records.parquet",
            out_dir,
            shard_count=args.shard_count,
            raw_dir=args.raw_dir,
            generated_at=args.generated_at,
        )
    except (OSError, ValueError) as exc:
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
