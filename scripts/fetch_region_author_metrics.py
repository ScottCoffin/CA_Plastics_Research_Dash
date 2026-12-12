"""Fetch career citation metrics for authors with files in non-California regions.

The shared cache is written to ``data/interim/region_author_metrics.json``. Author
lists are fetched from OpenAlex in batches of 100 and refreshed every 30 days.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.region_export import partition_region_author_ids  # noqa: E402
from atlas.ingest.author_metrics import (  # noqa: E402
    AUTHOR_ID,
    REGION_SCHEMA,
    Stop,
    _request_json,  # noqa: E402
    fetch_author_metrics,
    read_cache,
    robust_first_year,
    works_by_year,
    write_cache,
)
from atlas.ingest.openalex import (  # noqa: E402
    OPENALEX_BASE,
    OpenAlexRateLimitError,
    load_openalex_key,
)
from atlas.query import load_query_config, type_filters  # noqa: E402
from atlas.regions.atlas import atlas_regions  # noqa: E402
from atlas.util.budget import daily_logged_usage, resolve_openalex_budget  # noqa: E402
from atlas.util.cost import ApiCostLogger, OpenAlexUsageMetadataError  # noqa: E402

OUTPUT = Path("data/interim/region_author_metrics.json")
USAGE_LOG = Path("data/logs/api_usage.jsonl")
CAREER_MAX_AGE_DAYS = 180
SCHEMA = REGION_SCHEMA


def region_author_map(
    regions: list[str] | None = None, *, source="site", partition=Path("data/processed/global")
) -> dict[str, set[str]]:
    """Return author IDs by non-California region."""
    available = {region.slug for region in atlas_regions(ROOT) if region.slug != "california"}
    selected = set(regions) if regions else available
    unknown = selected - available
    if unknown:
        raise ValueError(
            f"unknown or unavailable non-California region(s): {', '.join(sorted(unknown))}"
        )
    if source == "partition":
        from atlas.regions.registry import load_registry

        registry = load_registry(ROOT / "regions/_registry.yml")
        codes = {
            r.slug: set(r.predicate.country_codes)
            for r in registry.regions
            if r.slug in selected and r.predicate
        }
        return partition_region_author_ids(partition, codes)
    return {
        slug: {
            path.stem
            for path in (ROOT / "site" / "data" / slug / "authors").glob("*.json")
            if AUTHOR_ID.fullmatch(path.stem)
        }
        for slug in sorted(selected)
    }


def region_author_ids(
    regions: list[str] | None = None, *, source="site", partition=Path("data/processed/global")
) -> list[str]:
    return sorted(
        set().union(*region_author_map(regions, source=source, partition=partition).values())
    )


def career_order(mapping: dict[str, set[str]], cache: dict[str, dict], stamp: str) -> list[str]:
    cutoff = date.fromisoformat(stamp) - timedelta(days=CAREER_MAX_AGE_DAYS)
    pending = {
        aid
        for ids in mapping.values()
        for aid in ids
        if aid not in cache or _career_stale(cache[aid], cutoff)
    }
    ordered = []
    seen = set()
    for slug in sorted(mapping, key=lambda s: (len(mapping[s] & pending), s)):
        next_ids = sorted((mapping[slug] & pending) - seen)
        ordered.extend(next_ids)
        seen.update(next_ids)
    return ordered


def cache_summary(
    mapping: dict[str, set[str]],
    before: dict,
    after: dict,
    credits: Decimal,
    status: str,
    stamp: str,
) -> dict:
    cutoff = date.fromisoformat(stamp) - timedelta(days=CAREER_MAX_AGE_DAYS)
    pending = {
        slug: sum(aid not in after or _career_stale(after[aid], cutoff) for aid in ids)
        for slug, ids in sorted(mapping.items())
    }
    return {
        "credits_spent": float(credits),
        "rows_added": len(set(after) - set(before)),
        "career_years_added": sum(
            after[aid].get("first_pub_year") is not None
            and (aid not in before or before[aid].get("first_pub_year") is None)
            for aid in after
        ),
        "pending_per_region": pending,
        "regions_completed": sorted(slug for slug, count in pending.items() if count == 0),
        "status": status,
    }


# Kept as a compatibility alias for callers and tests of the former region module.
fetch_region_metrics = fetch_author_metrics


def _report_series_coverage(cache, ids: list[str]) -> None:
    missing = sum("counts_by_year" not in cache.get(author_id, {}) for author_id in ids)
    print(f"authors without counts_by_year: {missing:,} of {len(ids):,}")


def _career_stale(row: dict, cutoff: date) -> bool:
    if not row.get("first_pub_year"):
        return True
    fetched = row.get("career_fetched_at")
    try:
        return not isinstance(fetched, str) or date.fromisoformat(fetched) < cutoff
    except ValueError:
        return True


def career_url(author_id: str, config: dict) -> str:
    """Build the same whole-record publication-year grouping request as California."""
    import urllib.parse

    filters = [f"authorships.author.id:{author_id}", *type_filters(config)]
    params = {"filter": ",".join(filters), "group_by": "publication_year"}
    return f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}"


def fetch_region_career_metrics(
    author_ids: list[str],
    cache: dict[str, dict],
    *,
    config: dict,
    request_json=_request_json,
    logger=None,
    budget=None,
    prior_cost: Decimal = Decimal(0),
    prior_credits: Decimal = Decimal(0),
    max_credits: Decimal | None = None,
    fetched_at: str | None = None,
    save=None,
    preserve_order: bool = False,
) -> tuple[dict[str, dict], Decimal]:
    """Fetch stale career starts one author at a time, preserving progress on a stop."""
    stamp = fetched_at or datetime.now(UTC).date().isoformat()
    cutoff = date.fromisoformat(stamp) - timedelta(days=CAREER_MAX_AGE_DAYS)
    pending = sorted(
        author_id
        for author_id in set(author_ids)
        if author_id not in cache or _career_stale(cache[author_id], cutoff)
    )
    if preserve_order:
        pending_set = set(pending)
        pending = [author_id for author_id in dict.fromkeys(author_ids) if author_id in pending_set]
    if not pending:
        return cache, Decimal(0)
    if logger is None or budget is None:
        raise ValueError("career fetch requires a cost logger and an OpenAlex budget")

    spent_cost = Decimal(0)
    spent_credits = Decimal(0)
    for position, author_id in enumerate(pending, 1):
        if max_credits is not None and spent_credits + 1 > max_credits:
            raise Stop("--max-credits limit reached before next career request")
        error = budget.reserve_error(
            cost_usd=prior_cost + spent_cost,
            credits=prior_credits + spent_credits,
        )
        if error:
            raise Stop(error)
        before = len(logger.request_metrics)
        try:
            body = request_json(career_url(author_id, config), logger=logger)
        except OpenAlexRateLimitError as exc:
            raise Stop(f"rate limited ({exc})") from exc
        except OpenAlexUsageMetadataError as exc:
            raise Stop(f"OpenAlex request failed ({exc})") from exc
        for record in logger.request_metrics[before:]:
            credits = Decimal(str(record.get("credits") or 10))
            spent_credits += credits
            spent_cost += credits * budget.cost_per_credit_usd
        counts = works_by_year(body if isinstance(body, dict) else {})
        cache[author_id] = {
            "h_index": None,
            "cited_by_count": None,
            "fetched_at": stamp,
            **cache.get(author_id, {}),
            "first_pub_year": robust_first_year(counts),
            "works_by_year": {str(year): count for year, count in sorted(counts.items())},
            "career_fetched_at": stamp,
        }
        if save is not None and position % 100 == 0:
            save(cache, stamp)
    if save is not None:
        save(cache, stamp)
    return cache, spent_credits


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--usage-log", type=Path, default=USAGE_LOG)
    parser.add_argument("--region", action="append", help="region slug; repeat to select several")
    parser.add_argument("--authors-from", choices=("site", "partition"), default="site")
    parser.add_argument("--smallest-region-first", action="store_true")
    parser.add_argument("--basic-first", action="store_true")
    parser.add_argument("--summary-json", type=Path)
    parser.add_argument("--offline", action="store_true", help="use the cache without requests")
    parser.add_argument("--max-credits", type=Decimal, help="maximum OpenAlex credits for this run")
    parser.add_argument("--career", action="store_true", help="refresh robust career start years")
    parser.add_argument(
        "--backfill-series",
        action="store_true",
        help="also refetch fresh cache rows lacking counts_by_year (citation histograms)",
    )
    parser.add_argument("--config", type=Path, default=Path("config/queries.yml"))
    args = parser.parse_args(argv)
    if args.max_credits is not None and args.max_credits < 0:
        parser.error("--max-credits must be non-negative")
    try:
        mapping = region_author_map(args.region, source=args.authors_from)
        ids = sorted(set().union(*mapping.values()))
    except ValueError as exc:
        print(f"region author metrics: {exc}", file=sys.stderr)
        return 2
    cache = read_cache(args.output)
    before = {aid: dict(row) for aid, row in cache.items()}
    stamp = datetime.now(UTC).date().isoformat()

    def save(rows, fetched):
        write_cache(args.output, rows, fetched, schema=REGION_SCHEMA)

    def emit_summary(credits, status):
        if args.summary_json:
            args.summary_json.parent.mkdir(parents=True, exist_ok=True)
            args.summary_json.write_text(
                json.dumps(
                    cache_summary(mapping, before, cache, credits, status, stamp), sort_keys=True
                )
                + "\n",
                encoding="utf-8",
            )

    if args.offline:
        write_cache(args.output, cache, stamp, schema=REGION_SCHEMA)
        print(f"region author metrics offline: {len(cache)} cached authors; {len(ids)} requested")
        _report_series_coverage(cache, ids)
        emit_summary(Decimal(0), "offline")
        return 0

    if args.max_credits == 0:
        print("region author metrics deferred: --max-credits is zero")
        emit_summary(Decimal(0), "deferred")
        return 0

    if args.career:
        load_openalex_key()
        budget = resolve_openalex_budget()
        prior_cost, prior_credits = daily_logged_usage(
            args.usage_log, cost_per_credit_usd=budget.cost_per_credit_usd
        )
        started = datetime.now(UTC).isoformat(timespec="seconds")
        config = load_query_config(args.config)
        spent = Decimal(0)
        status = "complete"
        with ApiCostLogger(f"region-author-career-{started}", args.usage_log) as logger:
            try:
                series_spent = Decimal(0)
                if args.basic_first or args.backfill_series:
                    # Missing rows and rows older than 30 days, so citation counts stay current.
                    cache, series_spent = fetch_author_metrics(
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
                spent = series_spent
                cache, career_spent = fetch_region_career_metrics(
                    career_order(mapping, cache, stamp) if args.smallest_region_first else ids,
                    cache,
                    config=config,
                    logger=logger,
                    budget=budget,
                    prior_cost=prior_cost + series_spent * budget.cost_per_credit_usd,
                    prior_credits=prior_credits + series_spent,
                    max_credits=(
                        args.max_credits - series_spent if args.max_credits is not None else None
                    ),
                    fetched_at=stamp,
                    save=save,
                    preserve_order=args.smallest_region_first,
                )
                spent += career_spent
            except Stop as exc:
                status = "deferred"
                save(cache, stamp)
                print(f"region author metrics deferred: {exc}")
            spent = sum(
                (Decimal(str(record.get("credits") or 10)) for record in logger.request_metrics),
                Decimal(0),
            )
        emit_summary(spent, status)
        print(f"region author metrics {status}: {len(cache)} cached authors; {spent} credits")
        _report_series_coverage(cache, ids)
        return 0

    pending = [
        author_id
        for author_id in ids
        if author_id not in cache
        or (args.backfill_series and "counts_by_year" not in cache[author_id])
        or date.fromisoformat(cache[author_id]["fetched_at"]) < date.today() - timedelta(days=30)
    ]
    if not pending:
        write_cache(args.output, cache, stamp, schema=REGION_SCHEMA)
        print(f"region author metrics complete: {len(cache)} cached authors; no refresh needed")
        _report_series_coverage(cache, ids)
        emit_summary(Decimal(0), "complete")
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
                force=(
                    [i for i in ids if i in cache and "counts_by_year" not in cache[i]]
                    if args.backfill_series
                    else ()
                ),
            )
        except Stop as exc:
            status = "deferred"
            save(cache, stamp)
            print(f"region author metrics deferred: {exc}")
        spent = sum(
            (Decimal(str(record.get("credits") or 10)) for record in logger.request_metrics),
            Decimal(0),
        )
    emit_summary(spent, status)
    print(f"region author metrics {status}: {len(cache)} cached authors; {spent} credits")
    _report_series_coverage(cache, ids)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
