"""Decide whether the weekly alert feed is ready, stale, or needs attention."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any

ISSUE_AFTER = timedelta(days=9)
DISPATCH_COOLDOWN = timedelta(hours=20)
SCHEDULED_RETRY_COOLDOWN = timedelta(minutes=30)


def _date(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _uploaded_week(run: dict[str, Any], artifact_root: Path | None) -> str | None:
    if "uploaded" in run:
        return run.get("week_start") if run["uploaded"] is True else None
    if artifact_root is None:
        return None
    status_path = artifact_root / str(run.get("databaseId", "")) / "alerts-feed-status.json"
    try:
        status = json.loads(status_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (
        isinstance(status, dict)
        and status.get("schema") == "alerts-feed-status.v1"
        and status.get("uploaded") is True
        and status.get("reason") in {"uploaded", "already_published", "already_ready"}
    ):
        return status.get("week_start")
    return None


def decide(
    runs: list[dict[str, Any]], *, now: datetime, artifact_root: Path | None = None
) -> dict[str, Any]:
    """Return a stable decision object from Actions run metadata and artifact evidence."""
    ordered = sorted(
        runs,
        key=lambda run: _date(run.get("createdAt")) or datetime.min.replace(tzinfo=UTC),
        reverse=True,
    )
    latest = ordered[0] if ordered else {}
    latest_status = latest.get("status", "missing")
    if latest_status in {"in_progress", "queued"}:
        return {
            "dispatch": False,
            "issue": False,
            "ready_run": None,
            "latest_run": latest,
            "reason": "run_in_progress",
        }

    now = now.astimezone(UTC)
    monday = datetime.combine(now.date() - timedelta(days=now.weekday()), time.min, UTC)
    expected_week = (monday.date() - timedelta(days=7)).isoformat()
    uploaded = [
        (run, week)
        for run in ordered
        if run.get("conclusion") == "success" and (week := _uploaded_week(run, artifact_root))
    ]
    ready = next((run for run, week in uploaded if week == expected_week), None)
    latest_created = _date(latest.get("createdAt"))
    latest_conclusion = latest.get("conclusion")
    current_attempt = latest_created is not None and latest_created >= monday
    failed = current_attempt and latest_conclusion in {"failure", "cancelled", "timed_out"}
    cooldown = (
        SCHEDULED_RETRY_COOLDOWN
        if failed and latest.get("event") == "schedule"
        else DISPATCH_COOLDOWN
    )
    if ready is not None:
        dispatch, issue, reason = False, False, "healthy"
    elif now < monday + timedelta(hours=13, minutes=47):
        dispatch, issue, reason = False, False, "waiting_for_weekly_feed"
    else:
        dispatch = not current_attempt or now - latest_created >= cooldown
        # Report a current failure immediately, or an extended gap since the last verified upload.
        history_run = uploaded[0][0] if uploaded else ordered[-1] if ordered else {}
        history_date = _date(history_run.get("createdAt"))
        issue = failed or history_date is None or now - history_date > ISSUE_AFTER
        reason = "stale_ready_feed" if dispatch else "dispatch_cooldown"
    return {
        "dispatch": dispatch,
        "issue": issue,
        "ready_run": ready,
        "latest_run": latest,
        "reason": reason,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-root", type=Path)
    args = parser.parse_args()
    try:
        payload = json.load(sys.stdin)
        runs = payload["runs"] if isinstance(payload, dict) else payload
        now = _date(payload.get("now")) if isinstance(payload, dict) else None
        result = decide(runs, now=now or datetime.now(UTC), artifact_root=args.artifact_root)
    except (KeyError, TypeError, ValueError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
