"""One-time, budget-capped OpenAlex delta assumptions probe.

The lead runs this script online. It uses the active global query, the shared
OpenAlex request client and accounting logger, and records a small sanitized
report. No result is used to advance production state.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

from atlas.ingest.global_raw import (
    DEFAULT_BUDGET,
    DEFAULT_CONFIG,
    DEFAULT_RAW_DIR,
    DEFAULT_USAGE_LOG,
    _accounted,
    _daily_budget,
    build_global_url,
)
from atlas.ingest.openalex import OPENALEX_BASE, _request_json, load_openalex_key
from atlas.query import load_query_config
from atlas.util.budget import daily_logged_usage
from atlas.util.cost import ApiCostLogger

SCHEMA = "global-delta-probe.v1"
UNKNOWN_ATTEMPT_RESERVE = Decimal(10)
HEADROOM_CREDITS = Decimal(2000)
HARD_MAX_CREDITS = Decimal(200)
URL_LIMIT = 8000
ID_RE = re.compile(r"^(?:https?://openalex\.org/)?W\d+$", re.IGNORECASE)


class ProbeError(RuntimeError):
    """A preflight or probe error that should be reported without a traceback."""


def recent_window(today: date) -> tuple[str, str]:
    end = today - timedelta(days=1)
    return (end - timedelta(days=29)).isoformat(), end.isoformat()


def old_month(today: date) -> tuple[str, str]:
    year = today.year - 10
    start = date(year, today.month, 1)
    if today.month == 12:
        stop = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        stop = date(year, today.month + 1, 1) - timedelta(days=1)
    return start.isoformat(), stop.isoformat()


def _ids_in_page(path: Path) -> list[str]:
    opener = gzip.open if path.suffix == ".gz" else open
    found: list[str] = []
    with opener(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(row, dict) or row.get("record_type") == "page_header":
                continue
            raw_id = row.get("id")
            if isinstance(raw_id, str):
                value = raw_id.rstrip("/").rsplit("/", 1)[-1]
                if ID_RE.fullmatch(value):
                    found.append(value.upper())
            if len(found) >= 100:
                break
    return list(dict.fromkeys(found))[:100]


def _load_ids(source: Path) -> list[str]:
    if not source.is_file():
        raise ProbeError(f"ID source does not exist: {source}")
    if source.suffix.lower() in {".txt", ".ids"}:
        values = re.split(r"[\s,]+", source.read_text(encoding="utf-8"))
        result = []
        for item in values:
            if not item:
                continue
            item = item.rstrip("/").rsplit("/", 1)[-1]
            if not ID_RE.fullmatch(item):
                raise ProbeError(f"invalid OpenAlex work ID in {source.name}")
            result.append(item.upper())
        return list(dict.fromkeys(result))[:100]
    return _ids_in_page(source)


def _default_ids_file(raw_dir: Path) -> Path | None:
    pages = raw_dir / "pages"
    candidates = [*pages.glob("*.jsonl.gz"), *raw_dir.glob("*.jsonl.gz")]
    return max(candidates, key=lambda item: item.stat().st_mtime) if candidates else None


def _rate_limit_request(logger: ApiCostLogger) -> dict[str, Any]:
    key = os.environ.get("OPENALEX_API_KEY") or os.environ.get("OPEN_ALEX_API_KEY")
    if not key:
        raise ProbeError("OPENALEX_API_KEY is not configured")
    url = f"{OPENALEX_BASE}/rate-limit"
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.status
            body = json.load(response)
    except urllib.error.HTTPError as error:
        status, body = error.code, {}
    if status != 200 or not isinstance(body, dict) or not isinstance(body.get("rate_limit"), dict):
        logger.record_account_balance_snapshot(url=url, status_code=status, snapshot=None)
        raise ProbeError(f"rate-limit request failed or had no rate_limit object (HTTP {status})")
    logger.record_account_balance_snapshot(url=url, status_code=status, snapshot=body["rate_limit"])
    return body["rate_limit"]


def _remaining_guard_credits(budget: Any, usage_log: Path) -> Decimal:
    cost, credits = daily_logged_usage(usage_log, cost_per_credit_usd=budget.cost_per_credit_usd)
    blocked = budget.reserve_error(cost_usd=cost, credits=credits)
    if blocked:
        raise ProbeError(f"budget guard refused start: {blocked}")
    by_credits = (
        budget.max_credits - credits if budget.max_credits is not None else Decimal("Infinity")
    )
    by_cost = (
        (budget.max_cost_usd - cost) / budget.cost_per_credit_usd
        if budget.max_cost_usd is not None
        else Decimal("Infinity")
    )
    return min(by_credits, by_cost)


def _provider_capacity(rate: dict[str, Any], budget: Any) -> Decimal:
    try:
        credits = Decimal(str(rate["credits_remaining"]))
        dollars = Decimal(str(rate["daily_remaining_usd"]))
    except (KeyError, ArithmeticError, ValueError) as error:
        raise ProbeError("rate-limit response is missing valid remaining allowance") from error
    if not credits.is_finite() or not dollars.is_finite() or credits < 0 or dollars < 0:
        raise ProbeError("rate-limit response has invalid remaining allowance")
    return min(credits, dollars / budget.cost_per_credit_usd)


def _request_url(config: dict[str, Any], start: str, stop: str, cursor: str) -> str:
    return build_global_url(config, start_date=start, end_date=stop, cursor=cursor, per_page=100)


def _ids_url(ids: list[str]) -> str:
    params = {"filter": "ids.openalex:" + "|".join(ids), "per-page": 100}
    url = f"{OPENALEX_BASE}/works?{urlencode(params)}"
    if len(url) > URL_LIMIT:
        raise ProbeError(f"100-ID request URL exceeds safety limit ({URL_LIMIT} characters)")
    return url


def _assert_no_forbidden_filters(url: str) -> None:
    filters = parse_qs(urlsplit(url).query).get("filter", [""])[0]
    if "from_updated_date" in filters or "from_created_date" in filters:
        raise ProbeError("from_updated_date and from_created_date filters are forbidden")


def _ids_from_response(body: dict[str, Any]) -> list[str]:
    rows = body.get("results", [])
    if not isinstance(rows, list):
        return []
    return [
        str(row["id"]).rstrip("/").rsplit("/", 1)[-1].upper()
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    ]


def _safe_url(url: str) -> str:
    # The shared client logs through ApiCostLogger.redact_url; apply the same
    # function to the report independently of the request logging path.
    from atlas.util.cost import redact_url

    return redact_url(url)


def make_plan(*, config: dict[str, Any], ids: list[str], today: date) -> list[dict[str, Any]]:
    recent_start, recent_end = recent_window(today)
    old_start, old_end = old_month(today)

    def recent(cursor: str) -> str:
        return _request_url(config, recent_start, recent_end, cursor)

    old = _request_url(config, old_start, old_end, "*")
    return [
        {"name": "recent_first_page", "url": recent("*"), "estimate_credits": 10},
        {
            "name": "recent_second_page",
            "url": recent("<cursor-from-first-page>"),
            "estimate_credits": 10,
        },
        {"name": "old_month", "url": old, "estimate_credits": 10},
        {"name": "id_batch", "url": _ids_url(ids) if ids else None, "estimate_credits": 1},
        {
            "name": "singleton",
            "url": f"{OPENALEX_BASE}/works/{ids[0]}" if ids else None,
            "estimate_credits": 1,
        },
    ]


def _probe_request(
    name: str,
    url: str,
    *,
    logger: ApiCostLogger,
    budget: Any,
    used: Decimal,
    cap: Decimal,
) -> tuple[dict[str, Any], dict[str, Any], Decimal]:
    expected = Decimal(1 if name in {"id_batch", "singleton"} else 10)
    _assert_no_forbidden_filters(url)
    if used + max(expected, UNKNOWN_ATTEMPT_RESERVE) > cap:
        raise ProbeError("sublimit reached")
    prior_cost, prior_credits = daily_logged_usage(
        logger.path, cost_per_credit_usd=budget.cost_per_credit_usd
    )
    refusal = budget.reserve_error(cost_usd=prior_cost, credits=prior_credits)
    if refusal:
        raise ProbeError(f"budget guard refused next request: {refusal}")
    before = len(logger.request_metrics)
    started = time.monotonic()
    # One attempt makes the hard run cap enforceable. Retry by rerunning the
    # probe; any unmetered 429 is conservatively charged 10 credits.
    body = _request_json(url, logger=logger, attempts=1)
    seconds = time.monotonic() - started
    metrics = logger.request_metrics[before:]
    credits, cost = _accounted(logger, before, budget.cost_per_credit_usd)
    status = int(metrics[-1]["status_code"]) if metrics else 200
    record: dict[str, Any] = {
        "name": name,
        "url": _safe_url(url),
        "http_status": status,
        "credits_charged": float(credits),
        "cost_usd": float(cost),
        "results_count": (
            len(body["results"])
            if isinstance(body.get("results"), list)
            else int(isinstance(body.get("id"), str))
        ),
        "ids_returned": _ids_from_response(body),
        "seconds": round(seconds, 4),
        "updated_date_present_count": sum(
            isinstance(item, dict) and bool(item.get("updated_date"))
            for item in body.get("results", [])
        )
        if isinstance(body.get("results", []), list)
        else int(bool(body.get("updated_date"))),
    }
    if isinstance(body.get("id"), str):
        record["returned_id"] = body["id"].rstrip("/").rsplit("/", 1)[-1].upper()
        record["updated_date_present"] = bool(body.get("updated_date"))
    used += credits
    if used > cap:
        raise ProbeError("reported response credits exceeded the configured sublimit")
    total_cost, total_credits = daily_logged_usage(
        logger.path, cost_per_credit_usd=budget.cost_per_credit_usd
    )
    actual_refusal = budget.actual_error(cost_usd=total_cost, credits=total_credits)
    if actual_refusal:
        raise ProbeError(f"budget guard stopped after response: {actual_refusal}")
    return body, record, used


def run_probe(args: argparse.Namespace) -> dict[str, Any]:
    cap = Decimal(str(args.max_credits))
    if cap <= 0 or cap > HARD_MAX_CREDITS:
        raise ProbeError("--max-credits must be greater than 0 and at most 200")
    config = load_query_config(args.config)
    now = datetime.now(UTC)
    raw_dir = args.raw_dir
    ids_path = args.ids_from or _default_ids_file(raw_dir)
    ids = _load_ids(ids_path) if ids_path else []
    if not args.dry_run and len(ids) < 1:
        raise ProbeError("no OpenAlex work IDs found for the ID batch")
    ids = ids[:100]
    plan = make_plan(config=config, ids=ids, today=now.date())
    for item in plan:
        if item["url"]:
            _assert_no_forbidden_filters(item["url"])
    if args.dry_run:
        print(json.dumps({"schema": SCHEMA, "planned_requests": plan}, indent=2))
        return {"schema": SCHEMA, "planned_requests": plan}

    load_openalex_key()
    budget = _daily_budget(args.budget)
    local_remaining = _remaining_guard_credits(budget, args.usage_log)
    run_id = "global-delta-probe-" + now.strftime("%Y%m%dT%H%M%SZ")
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "started_at_utc": now.isoformat(),
        "query_version": config.get("version"),
        "date_windows": {
            "recent": list(recent_window(now.date())),
            "old_month": list(old_month(now.date())),
        },
        "max_credits": float(cap),
        "headroom_credits_required": float(HEADROOM_CREDITS),
        "probes": [],
    }
    used = Decimal(0)
    with ApiCostLogger(run_id, args.usage_log) as logger:
        before = _rate_limit_request(logger)
        provider_capacity = _provider_capacity(before, budget)
        available = min(provider_capacity, local_remaining)
        if available < cap + HEADROOM_CREDITS:
            raise ProbeError(
                f"refusing start: remaining allowance {available} credits is below "
                f"{cap + HEADROOM_CREDITS} required (probe cap + 2,000 headroom)"
            )
        report["provider_before"] = before
        recent_start, recent_end = recent_window(now.date())
        first_url = _request_url(config, recent_start, recent_end, "*")
        body, row, used = _probe_request(
            "recent_first_page", first_url, logger=logger, budget=budget, used=used, cap=cap
        )
        report["probes"].append(row)
        report["recent_meta_count"] = (
            body.get("meta", {}).get("count") if isinstance(body.get("meta"), dict) else None
        )
        next_cursor = (
            body.get("meta", {}).get("next_cursor") if isinstance(body.get("meta"), dict) else None
        )
        if next_cursor and used + 10 <= cap:
            body, row, used = _probe_request(
                "recent_second_page",
                _request_url(config, recent_start, recent_end, str(next_cursor)),
                logger=logger,
                budget=budget,
                used=used,
                cap=cap,
            )
            report["probes"].append(row)
        if used + 10 <= cap:
            old_start, old_end = old_month(now.date())
            _, row, used = _probe_request(
                "old_month",
                _request_url(config, old_start, old_end, "*"),
                logger=logger,
                budget=budget,
                used=used,
                cap=cap,
            )
            report["probes"].append(row)
        if used + 1 <= cap:
            body, row, used = _probe_request(
                "id_batch", _ids_url(ids), logger=logger, budget=budget, used=used, cap=cap
            )
            requested = set(ids)
            returned = set(row["ids_returned"])
            row["requested_count"] = len(ids)
            row["returned_count"] = len(returned)
            row["missing_ids"] = sorted(requested - returned)
            row["returned_ids_not_requested"] = sorted(returned - requested)
            row["merged_or_redirected_ids"] = sorted(returned - requested)
            row["updated_date_present_count"] = (
                sum(
                    isinstance(item, dict) and bool(item.get("updated_date"))
                    for item in body.get("results", [])
                )
                if isinstance(body.get("results", []), list)
                else 0
            )
            report["probes"].append(row)
        if used + 1 <= cap:
            body, row, used = _probe_request(
                "singleton",
                f"{OPENALEX_BASE}/works/{ids[0]}",
                logger=logger,
                budget=budget,
                used=used,
                cap=cap,
            )
            row["requested_id"] = ids[0]
            row["returned_id"] = (
                body.get("id", "").rstrip("/").rsplit("/", 1)[-1].upper()
                if isinstance(body.get("id"), str)
                else None
            )
            row["updated_date_present"] = bool(body.get("updated_date"))
            report["probes"].append(row)
        after = _rate_limit_request(logger)
        report["provider_after"] = after
        report["provider_usage_delta"] = {
            name: _delta(before.get(name), after.get(name))
            for name in ("credits_used", "daily_used_usd")
        }
        report["credits_charged"] = float(used)
        report["completed_at_utc"] = datetime.now(UTC).isoformat()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(markdown_summary(report))
    return report


def _delta(before: Any, after: Any) -> float | None:
    try:
        return float(Decimal(str(after)) - Decimal(str(before)))
    except (ArithmeticError, ValueError, TypeError):
        return None


def markdown_summary(report: dict[str, Any]) -> str:
    lines = [
        "## OpenAlex global delta probe",
        "",
        f"- Credits charged: {report.get('credits_charged', 0)}",
        f"- Provider usage delta: `{report.get('provider_usage_delta', {})}`",
    ]
    for probe in report.get("probes", []):
        lines.append(
            f"- {probe['name']}: HTTP {probe['http_status']}, "
            f"{probe['results_count']} results, {probe['credits_charged']} credits, "
            f"{probe['seconds']} s"
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run", action="store_true", help="print planned requests without network"
    )
    parser.add_argument("--max-credits", type=float, default=200)
    parser.add_argument("--ids-from", type=Path, help="raw OpenAlex page or text file of work IDs")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--budget", type=Path, default=DEFAULT_BUDGET)
    parser.add_argument("--usage-log", type=Path, default=DEFAULT_USAGE_LOG)
    parser.add_argument(
        "--output", type=Path, default=Path("docs/api_notes/global_delta_probe.json")
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        run_probe(args)
    except (ProbeError, OSError, ValueError, RuntimeError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
