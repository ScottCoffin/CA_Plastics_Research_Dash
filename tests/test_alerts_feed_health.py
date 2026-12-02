from __future__ import annotations

from datetime import UTC, datetime, timedelta

from scripts.alerts_feed_health import decide

NOW = datetime(2026, 12, 1, 12, tzinfo=UTC)


def run(age_days: int, *, uploaded: bool | None = True, conclusion: str = "success") -> dict:
    item = {
        "databaseId": age_days + 100,
        "createdAt": (NOW - timedelta(days=age_days)).isoformat(),
        "status": "completed",
        "conclusion": conclusion,
        "url": "https://github.com/example/repo/actions/runs/123",
    }
    if uploaded is not None:
        item["uploaded"] = uploaded
    return item


def test_no_runs_dispatches_and_opens_issue() -> None:
    result = decide([], now=NOW)
    assert result["dispatch"] is True
    assert result["issue"] is True
    assert result["ready_run"] is None


def test_green_uploaded_fresh_run_is_healthy() -> None:
    result = decide([run(1)], now=NOW)
    assert result["dispatch"] is False
    assert result["issue"] is False
    assert result["reason"] == "healthy"


def test_green_skipped_run_is_not_ready() -> None:
    result = decide([run(0, uploaded=False)], now=NOW)
    assert result["ready_run"] is None
    assert result["dispatch"] is False  # recent run is inside the shared cooldown
    assert result["issue"] is False  # recorded runs do not yet span the issue window


def test_green_missing_artifact_is_not_ready() -> None:
    result = decide([run(1, uploaded=None)], now=NOW)
    assert result["ready_run"] is None
    assert result["dispatch"] is True
    assert result["issue"] is False


def test_no_ready_run_across_issue_window_opens_issue() -> None:
    result = decide([run(1, uploaded=None), run(10, uploaded=None)], now=NOW)
    assert result["ready_run"] is None
    assert result["issue"] is True


def test_ready_run_eight_days_old_dispatches() -> None:
    result = decide([run(8)], now=NOW)
    assert result["dispatch"] is True
    assert result["issue"] is False


def test_stale_ready_run_obeys_dispatch_cooldown() -> None:
    result = decide([run(8), run(0, uploaded=False)], now=NOW)
    assert result["dispatch"] is False
    assert result["reason"] == "dispatch_cooldown"


def test_ten_day_ready_run_opens_issue() -> None:
    result = decide([run(10)], now=NOW)
    assert result["dispatch"] is True
    assert result["issue"] is True
