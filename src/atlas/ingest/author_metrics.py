"""Shared cache and batch fetching for OpenAlex author career metrics."""

from __future__ import annotations

import json
import re
import urllib.parse
from collections.abc import Callable, Collection, Mapping
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from atlas.ingest.openalex import OPENALEX_BASE, OpenAlexRateLimitError, _request_json
from atlas.util.cost import ApiCostLogger, OpenAlexUsageMetadataError

BATCH = 100
SCHEMA = "author-metrics-v1"
LEGACY_SCHEMA = "region-author-metrics-v1"
REGION_SCHEMA = "region-author-metrics-v2"
AUTHOR_ID = re.compile(r"A\d+\Z")


def authors_url(ids: list[str]) -> str:
    params = {
        "filter": "openalex:" + "|".join(ids),
        "per-page": len(ids),
        "select": (
            "id,cited_by_count,summary_stats,works_count,counts_by_year,"
            "last_known_institutions,affiliations"
        ),
    }
    return f"{OPENALEX_BASE}/authors?{urllib.parse.urlencode(params)}"


class Stop(Exception):
    """A budget, rate, or usage-metadata stop that preserves fetched cache rows."""


def _metric(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _counts_by_year(value: object) -> list[dict[str, int]]:
    if not isinstance(value, list):
        return []
    counts = {}
    for item in value:
        if not isinstance(item, Mapping):
            continue
        year = _metric(item.get("year"))
        count = _metric(item.get("cited_by_count"))
        if year is not None and count is not None:
            counts[year] = count
    return [{"year": year, "cited_by_count": counts[year]} for year in sorted(counts)]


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


def works_by_year(body: Mapping[str, Any]) -> dict[int, int]:
    """Return whole-record work counts from a ``group_by=publication_year`` response."""
    out: dict[int, int] = {}
    groups = body.get("group_by")
    for group in groups if isinstance(groups, list) else []:
        if not isinstance(group, Mapping):
            continue
        try:
            year = int(str(group.get("key")))
            count = int(group.get("count") or 0)
        except (TypeError, ValueError):
            continue
        if count > 0:
            out[year] = out.get(year, 0) + count
    return out


def robust_first_year(counts: Mapping[int, int], *, window: int = 5) -> int | None:
    """Skip isolated early misattributions using the reference region's career-start rule."""
    years = sorted(year for year, count in counts.items() if count > 0)
    for year in years:
        if sum(counts.get(value, 0) for value in range(year, year + window + 1)) >= 2:
            return year
    return years[0] if years else None


def read_cache(path: str | Path) -> dict[str, dict[str, Any]]:
    """Read valid shared or legacy region metric cache rows."""
    source = Path(path)
    if not source.is_file():
        return {}
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, Mapping) or payload.get("schema") not in {
        SCHEMA,
        LEGACY_SCHEMA,
        REGION_SCHEMA,
    }:
        return {}
    schema = payload.get("schema")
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
        normalized = {
            "h_index": _metric(row.get("h_index")),
            "cited_by_count": _metric(row.get("cited_by_count")),
            "fetched_at": fetched,
        }
        if "counts_by_year" in row:
            normalized["counts_by_year"] = _counts_by_year(row.get("counts_by_year"))
        career_fetched = row.get("career_fetched_at") if schema == REGION_SCHEMA else None
        counts = row.get("works_by_year")
        if isinstance(career_fetched, str) and _valid_date(career_fetched):
            normalized["career_fetched_at"] = career_fetched
            normalized["first_pub_year"] = _metric(row.get("first_pub_year"))
            if isinstance(counts, Mapping):
                normalized["works_by_year"] = {
                    str(year): count
                    for year, count in counts.items()
                    if str(year).isdigit() and _metric(count) is not None
                }
        cache[author_id] = normalized
    return cache


def write_cache(
    path: str | Path,
    authors: Mapping[str, Mapping[str, Any]],
    fetched_at: str,
    *,
    schema: str = LEGACY_SCHEMA,
) -> None:
    """Atomically write rows; legacy is the default for the existing region CLI."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema": schema, "fetched_at": fetched_at, "authors": dict(sorted(authors.items()))}
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    temp.replace(target)


def fetch_author_metrics(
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
    force: Collection[str] = (),
) -> tuple[dict[str, dict[str, Any]], Decimal]:
    """Refresh stale rows, mutating and returning ``(cache, credits spent)``.

    ``force`` names rows to refetch even when fresh (``--backfill-series``: fresh rows that lack
    ``counts_by_year``)."""
    now = (
        datetime.now(UTC)
        if fetched_at is None
        else datetime.combine(date.fromisoformat(fetched_at), datetime.min.time(), tzinfo=UTC)
    )
    stamp = now.date().isoformat()
    cutoff = now.date() - timedelta(days=30)
    forced = set(force)
    pending = sorted(
        a
        for a in set(author_ids)
        if a not in cache
        or a in forced
        or not _valid_date(str(cache[a].get("fetched_at", "")))
        or date.fromisoformat(cache[a]["fetched_at"]) < cutoff
    )
    if offline or not pending:
        return cache, Decimal(0)
    if logger is None or budget is None:
        raise ValueError("online fetch requires a cost logger and an OpenAlex budget")
    spent_cost = Decimal(0)
    spent_credits = Decimal(0)
    for start in range(0, len(pending), BATCH):
        batch = pending[start : start + BATCH]
        if max_credits is not None and spent_credits + 1 > max_credits:
            raise Stop("--max-credits limit reached before next authors request")
        error = budget.reserve_error(
            cost_usd=prior_cost + spent_cost, credits=prior_credits + spent_credits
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
                if not isinstance(item, Mapping):
                    continue
                author_id = _short_author_id(item.get("id"))
                if author_id not in batch:
                    continue
                stats = item.get("summary_stats")
                stats = stats if isinstance(stats, Mapping) else {}
                cache[author_id] = {
                    **cache.get(author_id, {}),
                    "h_index": _metric(stats.get("h_index")),
                    "cited_by_count": _metric(item.get("cited_by_count")),
                    "counts_by_year": _counts_by_year(item.get("counts_by_year")),
                    "fetched_at": stamp,
                }
        if save is not None:
            save(cache, stamp)
    return cache, spent_credits
