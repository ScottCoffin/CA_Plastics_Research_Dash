"""Offline-testable safety helpers for the daily author cache workflow."""

from __future__ import annotations

import argparse
import json
import os
from decimal import Decimal
from pathlib import Path

from atlas.ingest.author_metrics import read_cache


def effective_cap(requested: str, weekday: int, remaining: Decimal | None) -> int:
    """Reserve 4,000 shared daily credits for the later works ingest."""
    try:
        value = int(requested)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_credits must be an integer from 0 to 6000") from exc
    if not 0 <= value <= 6000 or str(value) != requested:
        raise ValueError("max_credits must be an integer from 0 to 6000")
    if remaining is None or not remaining.is_finite() or remaining < 0:
        return 0
    return max(0, min(value, 1500 if weekday == 2 else 6000, int(remaining - 4000)))


def cache_floor(before: dict, after: dict) -> None:
    """Reject a cache that lost authors or previously resolved career years."""
    if not set(before) <= set(after):
        raise ValueError("author cache shrank")
    for author_id, row in before.items():
        if row.get("first_pub_year") is not None and after[author_id].get("first_pub_year") is None:
            raise ValueError(f"career year lost for {author_id}")


def provider_remaining() -> Decimal | None:
    """Use the existing authenticated rate-limit endpoint helper; unknown means no spend."""
    try:
        from probe_global_delta import _provider_capacity, _rate_limit_request

        from atlas.util.budget import resolve_openalex_budget
        from atlas.util.cost import ApiCostLogger

        budget = resolve_openalex_budget()
        with ApiCostLogger("author-upkeep-preflight", Path("data/logs/api_usage.jsonl")) as logger:
            return _provider_capacity(_rate_limit_request(logger), budget)
    except Exception:
        return None


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    cap = sub.add_parser("cap")
    cap.add_argument("--requested", required=True)
    cap.add_argument("--output", type=Path, required=True)
    check = sub.add_parser("check")
    check.add_argument("--before", type=Path, required=True)
    check.add_argument("--after", type=Path, required=True)
    summary = sub.add_parser("summary")
    summary.add_argument("--file", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "cap":
        from datetime import UTC, datetime

        try:
            allowed = effective_cap(
                args.requested, datetime.now(UTC).weekday(), provider_remaining()
            )
        except ValueError as exc:
            parser.error(str(exc))
        args.output.write_text(str(allowed), encoding="utf-8")
        if allowed == 0:
            print("::notice::Author upkeep skipped: no safe OpenAlex allowance is known.")
    elif args.command == "check":
        cache_floor(read_cache(args.before), read_cache(args.after))
    else:
        report = json.loads(args.file.read_text(encoding="utf-8"))
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as out:
            out.write("## Author metrics upkeep\n\n")
            for key in (
                "status",
                "credits_spent",
                "rows_added",
                "career_years_added",
                "regions_completed",
            ):
                out.write(f"- {key.replace('_', ' ').title()}: {report.get(key)}\n")
            out.write(
                "\nPending per region: "
                + json.dumps(report.get("pending_per_region", {}), sort_keys=True)
                + "\n"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
