"""Fetch career citation metrics for authors with files in non-California regions.

The shared cache is written to ``data/interim/region_author_metrics.json``. Author
lists are fetched from OpenAlex in batches of 100 and refreshed every 30 days.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from atlas.ingest.author_metrics import (  # noqa: E402
    AUTHOR_ID,
    Stop,
    fetch_author_metrics,
    read_cache,
    write_cache,
)
from atlas.ingest.author_metrics import LEGACY_SCHEMA as SCHEMA  # noqa: E402
from atlas.ingest.openalex import load_openalex_key  # noqa: E402
from atlas.regions.atlas import atlas_regions  # noqa: E402
from atlas.util.budget import daily_logged_usage, resolve_openalex_budget  # noqa: E402
from atlas.util.cost import ApiCostLogger  # noqa: E402

OUTPUT = Path("data/interim/region_author_metrics.json")
USAGE_LOG = Path("data/logs/api_usage.jsonl")


def region_author_ids(regions: list[str] | None = None) -> list[str]:
    """Return author ids with region author files, excluding California."""
    available = {region.slug for region in atlas_regions(ROOT) if region.slug != "california"}
    selected = set(regions) if regions else available
    unknown = selected - available
    if unknown:
        raise ValueError(
            f"unknown or unavailable non-California region(s): {', '.join(sorted(unknown))}"
        )
    return sorted(
        {
            path.stem
            for slug in selected
            for path in (ROOT / "site" / "data" / slug / "authors").glob("*.json")
            if AUTHOR_ID.fullmatch(path.stem)
        }
    )


# Kept as a compatibility alias for callers and tests of the former region module.
fetch_region_metrics = fetch_author_metrics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--usage-log", type=Path, default=USAGE_LOG)
    parser.add_argument("--region", action="append", help="region slug; repeat to select several")
    parser.add_argument("--offline", action="store_true", help="use the cache without requests")
    parser.add_argument("--max-credits", type=Decimal, help="maximum OpenAlex credits for this run")
    args = parser.parse_args(argv)
    if args.max_credits is not None and args.max_credits < 0:
        parser.error("--max-credits must be non-negative")
    try:
        ids = region_author_ids(args.region)
    except ValueError as exc:
        print(f"region author metrics: {exc}", file=sys.stderr)
        return 2
    cache = read_cache(args.output)
    stamp = datetime.now(UTC).date().isoformat()

    def save(rows, fetched):
        write_cache(args.output, rows, fetched, schema=SCHEMA)

    if args.offline:
        write_cache(args.output, cache, stamp, schema=SCHEMA)
        print(f"region author metrics offline: {len(cache)} cached authors; {len(ids)} requested")
        return 0

    pending = [
        author_id
        for author_id in ids
        if author_id not in cache
        or date.fromisoformat(cache[author_id]["fetched_at"]) < date.today() - timedelta(days=30)
    ]
    if not pending:
        write_cache(args.output, cache, stamp, schema=SCHEMA)
        print(f"region author metrics complete: {len(cache)} cached authors; no refresh needed")
        return 0
    load_openalex_key()
    budget = resolve_openalex_budget()
    prior_cost, prior_credits = daily_logged_usage(
        args.usage_log, cost_per_credit_usd=budget.cost_per_credit_usd
    )
    started = datetime.now(UTC).isoformat(timespec="seconds")
    spent = Decimal(0)
    status = "complete"
    with ApiCostLogger(f"region-author-metrics-{started}", args.usage_log) as logger:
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
            )
        except Stop as exc:
            status = f"deferred ({exc})"
            save(cache, stamp)
    print(f"region author metrics {status}: {len(cache)} cached authors; {spent} credits")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
