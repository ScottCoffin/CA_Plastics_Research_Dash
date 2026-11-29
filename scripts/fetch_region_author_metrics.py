"""Fetch career citation metrics for authors with files in non-California regions.

The shared cache is written to ``data/interim/region_author_metrics.json``. Author
lists are fetched from OpenAlex in batches of 100 and refreshed every 30 days.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from fetch_author_metrics import BATCH, authors_url  # noqa: E402

from atlas.ingest.openalex import (  # noqa: E402
    OpenAlexRateLimitError,
    _request_json,
    load_openalex_key,
)
from atlas.regions.atlas import atlas_regions  # noqa: E402
from atlas.util.budget import daily_logged_usage, resolve_openalex_budget  # noqa: E402
from atlas.util.cost import ApiCostLogger, OpenAlexUsageMetadataError  # noqa: E402

OUTPUT = Path("data/interim/region_author_metrics.json")
USAGE_LOG = Path("data/logs/api_usage.jsonl")
SCHEMA = "region-author-metrics-v1"
AUTHOR_ID = re.compile(r"A\d+\Z")


class Stop(Exception):
    """A budget, rate, or usage-metadata stop that preserves fetched cache rows."""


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


def read_cache(path: str | Path) -> dict[str, dict[str, Any]]:
    """Read valid cached metric rows, returning an empty cache for absent/malformed files."""
    source = Path(path)
    if not source.is_file():
        return {}
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, Mapping) or payload.get("schema") != SCHEMA:
        return {}
    rows = payload.get("authors")
    if not isinstance(rows, Mapping):
        return {}
    cache: dict[str, dict[str, Any]] = {}
    for author_id, row in rows.items():
        if (
            not isinstance(author_id, str)
            or not AUTHOR_ID.fullmatch(author_id)
            or not isinstance(row, Mapping)
        ):
            continue
        fetched = row.get("fetched_at")
        if not isinstance(fetched, str) or not _valid_date(fetched):
            continue
        cache[author_id] = {
            "h_index": _metric(row.get("h_index")),
            "cited_by_count": _metric(row.get("cited_by_count")),
            "fetched_at": fetched,
        }
    return cache


def _metric(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _valid_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return len(value) == 10


def _short_author_id(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    short = value.rsplit("/", 1)[-1]
    return short if AUTHOR_ID.fullmatch(short) else None


def _metric_row(row: object, fetched_at: str) -> tuple[str, dict[str, Any]] | None:
    if not isinstance(row, Mapping):
        return None
    author_id = _short_author_id(row.get("id"))
    if author_id is None:
        return None
    stats = row.get("summary_stats")
    stats = stats if isinstance(stats, Mapping) else {}
    return author_id, {
        "h_index": _metric(stats.get("h_index")),
        "cited_by_count": _metric(row.get("cited_by_count")),
        "fetched_at": fetched_at,
    }


def write_cache(
    path: str | Path, authors: Mapping[str, Mapping[str, Any]], fetched_at: str
) -> None:
    """Atomically write the cache in its stable, documented schema."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema": SCHEMA, "fetched_at": fetched_at, "authors": dict(sorted(authors.items()))}
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    temp.replace(target)


def fetch_region_metrics(
    author_ids: list[str],
    cache: dict[str, dict[str, Any]],
    *,
    request_json: Callable[..., dict[str, Any]] = _request_json,
    logger: ApiCostLogger | None = None,
    budget: Any = None,
    prior_cost: Decimal = Decimal(0),
    prior_credits: Decimal = Decimal(0),
    max_credits: Decimal | None = None,
    fetched_at: str | None = None,
    offline: bool = False,
    save: Callable[[Mapping[str, Mapping[str, Any]], str], None] | None = None,
) -> tuple[dict[str, dict[str, Any]], Decimal]:
    """Refresh stale author rows and return ``(cache, credits_spent_this_run)``."""
    now = (
        datetime.now(UTC)
        if fetched_at is None
        else datetime.combine(date.fromisoformat(fetched_at), datetime.min.time(), tzinfo=UTC)
    )
    stamp = now.date().isoformat()
    cutoff = now.date() - timedelta(days=30)
    pending = sorted(
        author_id
        for author_id in set(author_ids)
        if author_id not in cache
        or not _valid_date(str(cache[author_id].get("fetched_at", "")))
        or date.fromisoformat(cache[author_id]["fetched_at"]) < cutoff
    )
    if offline or not pending:
        return cache, Decimal(0)
    if logger is None or budget is None:
        raise ValueError("online fetch requires a cost logger and an OpenAlex budget")
    spent_cost = Decimal(0)
    spent_credits = Decimal(0)
    for start in range(0, len(pending), BATCH):
        batch = pending[start : start + BATCH]
        if max_credits is not None and spent_credits + Decimal(1) > max_credits:
            raise Stop("--max-credits limit reached before next authors request")
        error = budget.reserve_error(
            cost_usd=prior_cost + spent_cost,
            credits=prior_credits + spent_credits,
        )
        if error:
            raise Stop(error)
        before = len(logger.request_metrics)
        try:
            body = request_json(authors_url(batch), logger=logger)
        except OpenAlexRateLimitError as exc:
            raise Stop(f"rate limited ({exc})") from exc
        except OpenAlexUsageMetadataError as exc:
            raise Stop(f"OpenAlex request failed ({exc})") from exc
        for record in logger.request_metrics[before:]:
            credits = Decimal(str(record.get("credits") or 10))
            spent_credits += credits
            spent_cost += credits * budget.cost_per_credit_usd
        results = body.get("results") if isinstance(body, Mapping) else None
        if isinstance(results, list):
            for item in results:
                metric = _metric_row(item, stamp)
                if metric is not None and metric[0] in batch:
                    cache[metric[0]] = metric[1]
        if save is not None:
            save(cache, stamp)
    return cache, spent_credits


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

    def save(rows: Mapping[str, Mapping[str, Any]], fetched: str) -> None:
        write_cache(args.output, rows, fetched)

    if args.offline:
        write_cache(args.output, cache, stamp)
        print(f"region author metrics offline: {len(cache)} cached authors; {len(ids)} requested")
        return 0

    pending = [
        author_id
        for author_id in ids
        if author_id not in cache
        or date.fromisoformat(cache[author_id]["fetched_at"]) < date.today() - timedelta(days=30)
    ]
    if not pending:
        write_cache(args.output, cache, stamp)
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
            cache, spent = fetch_region_metrics(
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
