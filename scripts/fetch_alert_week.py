"""Build the weekly "new works" alert feed (ALERTS-GLOBAL slice 1).

Writes one ``alerts-week-v1`` JSON file for a Monday..Sunday week (publication date, UTC).

    py -3.14 scripts/fetch_alert_week.py --week 2026-11-23 --out alerts_week.json
    py -3.14 scripts/fetch_alert_week.py --fixtures tests/fixtures/alerts/week --out out.json

``--fixtures DIR`` reads ``DIR/pages/*.json`` (works responses, in order) and optionally
``DIR/sources/*.json`` (sources responses, one per batch) and makes no network calls. A
fixture file with an ``error`` key simulates a failed request. Live runs use the OpenAlex
key, the daily USD guard and the ingest cost log (``atlas.ingest.global_raw``).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from atlas.alerts import feed  # noqa: E402
from atlas.ingest.global_raw import (  # noqa: E402
    _accounted,
    _daily_budget,
    build_global_url,
    query_hash,
)
from atlas.ingest.normalize import compact_id  # noqa: E402
from atlas.ingest.openalex import (  # noqa: E402
    PRIMARY_KEY_VAR,
    OpenAlexRateLimitError,
    _request_json,
    load_openalex_key,
)
from atlas.query import load_query_config  # noqa: E402
from atlas.regions.registry import regions  # noqa: E402
from atlas.util.budget import daily_logged_usage  # noqa: E402
from atlas.util.cost import ApiCostLogger, OpenAlexUsageMetadataError  # noqa: E402

CONFIG_PATH = ROOT / "config" / "queries.yml"
TAXONOMY_PATH = ROOT / "config" / "taxonomy.yml"
BUDGET_PATH = ROOT / "config" / "budget.yml"
USAGE_LOG = ROOT / "data" / "logs" / "api_usage.jsonl"
DEFAULT_OUT = Path("alerts_week.json")
DEFAULT_MAX_PAGES = 10
RETRY_SLEEP_SECONDS = 5.0


def _load_yaml(path: Path) -> dict[str, Any]:
    import yaml

    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must hold a YAML mapping")
    return data


DEFAULT_INSTITUTION_REGISTRY = ROOT / "data" / "processed" / "institutions.parquet"


def load_institution_regions(path: Path | None) -> dict[str, dict[str, Any]]:
    """Map ``{institution id: {"region": ..., "country_code": ...}}``.

    Default: the committed, owner-reviewed institution registry (the same file the region
    predicates name as ``institution_registry``), so CI can apply the California rule.
    A ``.json`` path is read as an explicit map; a missing default file gives an empty map.
    """

    if path is None:
        path = DEFAULT_INSTITUTION_REGISTRY
        if not path.is_file():
            return {}
    if path.suffix == ".parquet":
        import pyarrow.parquet as pq

        table = pq.read_table(path, columns=["openalex_id", "region", "country_code"])
        out: dict[str, dict[str, Any]] = {}
        for row in table.to_pylist():
            inst = compact_id(row["openalex_id"])
            if inst:
                out[inst] = {"region": row["region"], "country_code": row["country_code"]}
        return out
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise ValueError("institution regions must be a JSON object")
    return {compact_id(key): dict(value) for key, value in raw.items() if compact_id(key)}


class FixtureOpenAlex:
    """Replays fixture works pages; the same ``get`` contract as ``LiveOpenAlex``."""

    def __init__(self, pages: Sequence[Mapping[str, Any]], page_budget: feed.PageBudget) -> None:
        self._pages = list(pages)
        self._next = 0
        self.page_budget = page_budget

    def get(self, cursor: str) -> dict[str, Any]:
        self.page_budget.take()
        if self._next >= len(self._pages):
            raise feed.FetchStop("partial", "fixture pages ran out before the cursor ended")
        body = self._pages[self._next]
        self._next += 1
        if "error" in body:
            raise RuntimeError(str(body["error"]))
        return dict(body)


def fixture_call(batches: Sequence[Mapping[str, Any]]) -> Callable[[str], dict[str, Any]]:
    """Replays fixture sources responses in order, one per batch."""

    queue = list(batches)

    def call(_url: str) -> dict[str, Any]:
        if not queue:
            raise RuntimeError("no fixture source batch left")
        body = dict(queue.pop(0))
        if "error" in body:
            raise RuntimeError(str(body["error"]))
        return body

    return call


class LiveOpenAlex:
    """Budget-guarded OpenAlex calls. Every HTTP attempt is charged and counted."""

    def __init__(
        self,
        *,
        config: Mapping[str, Any],
        week_start: date,
        week_end: date,
        budget: Any,
        logger: Any,
        prior_cost: Decimal,
        prior_credits: Decimal,
        page_budget: feed.PageBudget,
        request: Callable[..., dict[str, Any]] = _request_json,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config
        self.week_start = week_start
        self.week_end = week_end
        self.budget = budget
        self.logger = logger
        self.prior_cost = prior_cost
        self.prior_credits = prior_credits
        self.page_budget = page_budget
        self.request = request
        self.sleep = sleep
        self.spent_cost = Decimal(0)
        self.spent_credits = Decimal(0)

    def _check_daily(self, extra_credits: Decimal = Decimal(0)) -> None:
        cost = self.prior_cost + self.spent_cost
        credits = self.prior_credits + self.spent_credits + extra_credits
        error = self.budget.reserve_error(cost_usd=cost, credits=credits)
        if error:
            raise feed.FetchStop("exhausted", error)
        if self.budget.max_credits is not None and credits > self.budget.max_credits:
            raise feed.FetchStop("exhausted", "OpenAlex credit limit reached")
        planned_cost = cost + extra_credits * self.budget.cost_per_credit_usd
        if self.budget.max_cost_usd is not None and planned_cost > self.budget.max_cost_usd:
            raise feed.FetchStop("exhausted", "OpenAlex cost limit reached")

    def _call(self, url: str) -> tuple[dict[str, Any], Decimal]:
        """One HTTP attempt. Returns the body and the credits it cost (charged even on 429)."""

        start = len(self.logger.request_metrics)
        try:
            body = self.request(url, logger=self.logger, attempts=1)
        except OpenAlexRateLimitError:
            self._charge(start)
            raise
        except OpenAlexUsageMetadataError as exc:
            raise feed.FetchStop("partial", f"unknown OpenAlex usage: {exc}") from exc
        return body, self._charge(start)

    def _charge(self, start: int) -> Decimal:
        try:
            credits, cost = _accounted(self.logger, start, self.budget.cost_per_credit_usd)
        except OpenAlexUsageMetadataError as exc:
            raise feed.FetchStop("partial", f"unknown OpenAlex usage: {exc}") from exc
        self.spent_credits += credits
        self.spent_cost += cost
        return credits

    def get(self, cursor: str) -> dict[str, Any]:
        """One works page. Retries (429 bursts) count against the same ``max_pages`` cap."""

        url = build_global_url(
            self.config,
            start_date=self.week_start.isoformat(),
            end_date=self.week_end.isoformat(),
            cursor=cursor,
            per_page=feed.PAGE_SIZE,
        )
        while True:
            self.page_budget.take()
            self._check_daily(Decimal(feed.CREDITS_PER_PAGE))
            try:
                body, credits = self._call(url)
            except OpenAlexRateLimitError:
                self.sleep(RETRY_SLEEP_SECONDS)
                continue
            break
        if credits > feed.CREDITS_PER_PAGE:
            raise feed.FetchStop("partial", f"unexpected page pricing: {credits} credits")
        return body

    def call_sources(self, url: str) -> dict[str, Any]:
        """One sources batch (not a works page, so it does not use the page cap)."""

        self._check_daily()
        body, _credits = self._call(url)
        return body


def run_live(
    *,
    config: Mapping[str, Any],
    week_start: date,
    week_end: date,
    max_pages: int,
    finish: Callable[[list[dict[str, Any]], str, Callable[[str], dict[str, Any]]], dict[str, Any]],
) -> dict[str, Any]:
    """Fetch the week's works, then build the payload with ``finish`` while the cost log is open."""

    budget = _daily_budget(BUDGET_PATH)
    prior_cost, prior_credits = daily_logged_usage(
        USAGE_LOG, cost_per_credit_usd=budget.cost_per_credit_usd
    )
    with ApiCostLogger(f"alerts-week-{week_start.isoformat()}", USAGE_LOG) as logger:
        client = LiveOpenAlex(
            config=config,
            week_start=week_start,
            week_end=week_end,
            budget=budget,
            logger=logger,
            prior_cost=prior_cost,
            prior_credits=prior_credits,
            page_budget=feed.PageBudget(max_pages),
        )
        works, status = feed.collect_works(client)
        payload = finish(works, status, client.call_sources)
        print(f"OpenAlex credits this run: {client.spent_credits}")
        return payload


def build_week(
    *,
    week_start: date,
    week_end: date,
    works_raw: Sequence[Mapping[str, Any]],
    status: str,
    source_call: Callable[[str], Mapping[str, Any]],
    institution_regions: Mapping[str, Mapping[str, Any]],
    config: Mapping[str, Any],
    taxonomy: Mapping[str, Any],
    generated_at: str,
) -> dict[str, Any]:
    rules = feed.place_rules(regions())
    works = [
        feed.normalize_work(
            work, taxonomy=taxonomy, rules=rules, institution_regions=institution_regions
        )
        for work in works_raw
    ]
    works = [work for work in works if work["id"]]
    source_ids = {work["source_id"] for work in works if work["source_id"]}
    sources, missing = feed.fetch_source_metrics(source_ids, source_call) if works else ([], [])
    return feed.build_payload(
        week_start=week_start,
        week_end=week_end,
        query_version=str(config["version"]),
        query_hash=query_hash(config),
        taxonomy_version=str(taxonomy.get("version", "")),
        status=status,
        works=works,
        sources=sources,
        sources_missing=missing,
        generated_at=generated_at,
    )


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--week", help="any date in the target week (YYYY-MM-DD); default: previous week"
    )
    parser.add_argument(
        "--fixtures", type=Path, help="read pages and sources from this folder (no network)"
    )
    parser.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--institution-regions",
        type=Path,
        help="institution map: registry .parquet or reviewed JSON "
        "(default: data/processed/institutions.parquet)",
    )
    parser.add_argument(
        "--generated-at", help="timestamp to store (default: now; fixtures use the week end)"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if args.max_pages < 1:
        print("--max-pages must be at least 1", file=sys.stderr)
        return 2
    today = datetime.now(UTC).date()
    if args.week:
        week_start, week_end = feed.week_bounds(date.fromisoformat(args.week))
    else:
        week_start, week_end = feed.previous_week_bounds(today)
    config = load_query_config(CONFIG_PATH)
    taxonomy = _load_yaml(TAXONOMY_PATH)
    institution_regions = load_institution_regions(args.institution_regions)

    if args.fixtures is not None:
        generated_at = args.generated_at or f"{week_end.isoformat()}T00:00:00Z"
        pages = _read_json_folder(args.fixtures / "pages")
        batches = _read_json_folder(args.fixtures / "sources")
        page_budget = feed.PageBudget(args.max_pages)
        works_raw, status = feed.collect_works(FixtureOpenAlex(pages, page_budget))
        payload = build_week(
            week_start=week_start,
            week_end=week_end,
            works_raw=works_raw,
            status=status,
            source_call=fixture_call(batches),
            institution_regions=institution_regions,
            config=config,
            taxonomy=taxonomy,
            generated_at=generated_at,
        )
    else:
        load_openalex_key()
        if not os.environ.get(PRIMARY_KEY_VAR):
            print("::notice::OPENALEX_API_KEY is not set; no alert week was built.")
            return 0
        generated_at = args.generated_at or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        payload = run_live(
            config=config,
            week_start=week_start,
            week_end=week_end,
            max_pages=args.max_pages,
            finish=lambda works, status, call: build_week(
                week_start=week_start,
                week_end=week_end,
                works_raw=works,
                status=status,
                source_call=call,
                institution_regions=institution_regions,
                config=config,
                taxonomy=taxonomy,
                generated_at=generated_at,
            ),
        )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(feed.dumps_payload(payload))
    span = f"{payload['week_start']}..{payload['week_end']}"
    print(f"{payload['status']}: {payload['count']} works for {span}")
    return 0


def _read_json_folder(folder: Path) -> list[dict[str, Any]]:
    if not folder.is_dir():
        return []
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))]


if __name__ == "__main__":
    raise SystemExit(main())
