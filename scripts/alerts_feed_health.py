"""Decide whether the weekly alert feed is ready, stale, or needs attention."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

STALE_AFTER = timedelta(days=7, hours=6)
ISSUE_AFTER = timedelta(days=9)
DISPATCH_COOLDOWN = timedelta(hours=20)


def _date(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _artifact_uploaded(run: dict[str, Any], artifact_root: Path | None) -> bool:
    if "uploaded" in run:
        return run["uploaded"] is True
    if artifact_root is None:
        return False
    status_path = artifact_root / str(run.get("databaseId", "")) / "alerts-feed-status.json"
    try:
        status = json.loads(status_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (
        status.get("schema") == "alerts-feed-status.v1"
        and status.get("uploaded") is True
        and status.get("reason") == "uploaded"
    )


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

    ready = next(
        (
            run
            for run in ordered
            if run.get("conclusion") == "success" and _artifact_uploaded(run, artifact_root)
        ),
        None,
    )
    latest_created = _date(latest.get("createdAt"))
    latest_conclusion = latest.get("conclusion")
    failed = latest_conclusion in {"failure", "cancelled", "timed_out"}
    dispatch_cooldown_passed = latest_created is None or now - latest_created > DISPATCH_COOLDOWN
    stale_ready = ready is None or (
        (ready_created := _date(ready.get("createdAt"))) is None
        or now - ready_created > STALE_AFTER
    )
    dispatch = (stale_ready or failed) and dispatch_cooldown_passed
    if ready is None:
        # Runs from before the status artifact carry no evidence. Raise an issue only once the
        # recorded runs span the issue window without a ready week (or there are no runs).
        oldest_created = _date(ordered[-1].get("createdAt")) if ordered else None
        issue = failed or oldest_created is None or now - oldest_created > ISSUE_AFTER
    else:
        issue = failed
        ready_created = _date(ready.get("createdAt"))
        issue = issue or ready_created is None or now - ready_created > ISSUE_AFTER

    if dispatch:
        reason = "stale_ready_feed" if stale_ready else "failed_run"
    elif (stale_ready or failed) and not dispatch_cooldown_passed:
        reason = "dispatch_cooldown"
    elif ready is None:
        reason = "no_ready_run"
    else:
        reason = "healthy" if not stale_ready else "stale_ready_feed"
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
