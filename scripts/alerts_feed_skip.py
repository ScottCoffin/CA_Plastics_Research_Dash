"""Skip an alert feed build when a successful Actions run already published its week."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any


def target_week(now: datetime) -> str:
    """Return the previous Monday for the current UTC start time."""
    current = now.astimezone(UTC).date()
    monday = current - timedelta(days=current.weekday())
    return (monday - timedelta(days=7)).isoformat()


def earlier_published_week(
    runs: list[dict[str, Any]], *, week_start: str, artifact_root: Path
) -> dict[str, Any] | None:
    """Return the first successful run whose status artifact proves this week is published."""
    for run in runs:
        if run.get("conclusion") != "success":
            continue
        path = artifact_root / str(run.get("databaseId", "")) / "alerts-feed-status.json"
        try:
            status = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (
            isinstance(status, dict)
            and status.get("schema") == "alerts-feed-status.v1"
            and status.get("uploaded") is True
            and status.get("week_start") == week_start
            and status.get("reason") in {"uploaded", "already_published", "already_ready"}
        ):
            return status
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-root", required=True, type=Path)
    parser.add_argument("--status-out", type=Path)
    args = parser.parse_args()
    try:
        runs = json.load(sys.stdin)
        week = target_week(datetime.now(UTC))
        status = earlier_published_week(runs, week_start=week, artifact_root=args.artifact_root)
    except (TypeError, ValueError) as error:
        print(f"error: invalid Actions run data: {error}", file=sys.stderr)
        return 2
    skip = status is not None
    print(f"skip={'true' if skip else 'false'}")
    if skip and args.status_out:
        args.status_out.write_text(
            json.dumps(
                {
                    "schema": "alerts-feed-status.v1",
                    "uploaded": True,
                    "week_start": week,
                    "works": status.get("works"),
                    "reason": "already_published",
                },
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        print(
            f"::notice::week {week} was already published by an earlier successful run.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
