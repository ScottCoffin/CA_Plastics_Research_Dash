"""Fetch cached OpenAlex career metrics for authors with enough global works."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from atlas.ingest.author_metrics import (  # noqa: E402
    SCHEMA,
    Stop,
    fetch_author_metrics,
    read_cache,
    write_cache,
)
from atlas.ingest.openalex import load_openalex_key  # noqa: E402
from atlas.util.budget import daily_logged_usage, resolve_openalex_budget  # noqa: E402
from atlas.util.cost import ApiCostLogger  # noqa: E402

DEFAULT_PARTITION = ROOT / "data/processed/global"
DEFAULT_OUTPUT = ROOT / "data/interim/global_author_metrics.json"
REGION_CACHE = ROOT / "data/interim/region_author_metrics.json"
USAGE_LOG = ROOT / "data/logs/api_usage.jsonl"


def global_author_ids(partition: Path, min_works: int = 3) -> list[str]:
    """Select distinct authors with ``min_works`` corpus works."""
    import duckdb

    path = (partition / "authorships.parquet").resolve().as_posix().replace("'", "''")
    con = duckdb.connect()
    try:
        rows = con.execute(
            f"SELECT author_id FROM read_parquet('{path}') WHERE author_id IS NOT NULL "
            "GROUP BY author_id HAVING COUNT(DISTINCT work_id) >= ? ORDER BY author_id",
            [min_works],
        ).fetchall()
    finally:
        con.close()
    return [row[0] for row in rows]


def _report_series_coverage(cache, ids: list[str]) -> None:
    missing = sum(not cache.get(author_id, {}).get("counts_by_year") for author_id in ids)
    print(f"authors without counts_by_year: {missing:,} of {len(ids):,}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partition", type=Path, default=DEFAULT_PARTITION)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--region-cache", type=Path, default=REGION_CACHE)
    parser.add_argument("--usage-log", type=Path, default=USAGE_LOG)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--max-credits", type=Decimal)
    parser.add_argument("--min-works", type=int, default=3)
    parser.add_argument("--limit", type=int, help="fetch only the first N selected authors")
    parser.add_argument(
        "--backfill-series",
        action="store_true",
        help="also refetch fresh cache rows lacking counts_by_year (citation histograms)",
    )
    args = parser.parse_args(argv)
    if args.min_works < 1:
        parser.error("--min-works must be positive")
    if args.limit is not None and args.limit < 0:
        parser.error("--limit must be non-negative")
    if args.max_credits is not None and args.max_credits < 0:
        parser.error("--max-credits must be non-negative")

    ids = global_author_ids(args.partition, args.min_works)
    if args.limit is not None:
        ids = ids[: args.limit]
    cache = read_cache(args.output)
    for author_id, row in read_cache(args.region_cache).items():
        prior = cache.get(author_id)
        if prior is None or row["fetched_at"] > prior["fetched_at"]:
            cache[author_id] = row
    stamp = datetime.now(UTC).date().isoformat()

    def save(rows, fetched):
        write_cache(args.output, rows, fetched, schema=SCHEMA)

    if args.offline:
        save(cache, stamp)
        print(f"global author metrics offline: {len(cache)} cached; {len(ids)} requested")
        _report_series_coverage(cache, ids)
        return 0
    pending = [
        a
        for a in ids
        if a not in cache
        or (args.backfill_series and "counts_by_year" not in cache[a])
        or (
            datetime.fromisoformat(stamp).date()
            - datetime.fromisoformat(cache[a]["fetched_at"]).date()
        ).days
        > 30
    ]
    if not pending:
        save(cache, stamp)
        print(f"global author metrics complete: {len(cache)} cached; no refresh needed")
        _report_series_coverage(cache, ids)
        return 0

    load_openalex_key()
    budget = resolve_openalex_budget()
    prior_cost, prior_credits = daily_logged_usage(
        args.usage_log, cost_per_credit_usd=budget.cost_per_credit_usd
    )
    started = datetime.now(UTC).isoformat(timespec="seconds")
    spent = Decimal(0)
    status = "complete"
    with ApiCostLogger(f"global-author-metrics-{started}", args.usage_log) as logger:
        try:
            cache, spent = fetch_author_metrics(
                ids,
                cache,
                logger=logger,
                budget=budget,
                prior_cost=prior_cost,
                prior_credits=prior_credits,
                max_credits=args.max_credits,
                fetched_at=stamp,
                save=save,
                force=(
                    [i for i in ids if i in cache and "counts_by_year" not in cache[i]]
                    if args.backfill_series
                    else ()
                ),
            )
        except Stop as exc:
            status = f"deferred ({exc})"
            save(cache, stamp)
    print(f"global author metrics {status}: {len(cache)} cached authors; {spent} credits")
    _report_series_coverage(cache, ids)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
