from __future__ import annotations

from datetime import UTC, datetime, timedelta

from scripts.alerts_feed_health import decide

NOW = datetime(2026, 12, 1, 12, tzinfo=UTC)


def run(age_days: int, *, uploaded: bool | None = True, conclusion: str = "success") -> dict:
    created = NOW - timedelta(days=age_days)
    item = {
        "databaseId": age_days + 100,
        "createdAt": created.isoformat(),
        "status": "completed",
        "conclusion": conclusion,
        "url": "https://github.com/example/repo/actions/runs/123",
    }
    if uploaded is not None:
        item["uploaded"] = uploaded
        item["week_start"] = (created.date() - timedelta(days=created.weekday() + 7)).isoformat()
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


def test_monday_recovery_ignores_the_previous_weeks_sunday_conflict(tmp_path) -> None:
    prior_upload = {**run(0, uploaded=None), "createdAt": "2026-12-01T12:53:14Z"}
    previous_receipt = tmp_path / str(prior_upload["databaseId"])
    previous_receipt.mkdir()
    (previous_receipt / "alerts-feed-status.json").write_text(
        '{"schema":"alerts-feed-status.v1","uploaded":true,'
        '"reason":"uploaded","week_start":"2026-11-23"}',
        encoding="utf-8",
    )
    sunday_conflict = {
        **run(1, uploaded=False, conclusion="failure"),
        "createdAt": "2026-12-06T19:30:28Z",
    }
    runs = [sunday_conflict, prior_upload]
    monday = datetime(2026, 12, 7, 13, 47, tzinfo=UTC)
    early = decide(runs, now=monday - timedelta(minutes=1), artifact_root=tmp_path)
    assert early["reason"] == "waiting_for_weekly_feed"
    assert early["dispatch"] is False
    result = decide(runs, now=monday, artifact_root=tmp_path)
    assert result["dispatch"] is True
    assert result["issue"] is False


def test_monday_recovery_retries_a_failed_scheduled_run_and_respects_ready_feed() -> None:
    failed = {
        **run(0, uploaded=False, conclusion="failure"),
        "createdAt": "2026-12-07T13:17:00Z",
        "event": "schedule",
    }
    monday = datetime(2026, 12, 7, 13, 47, tzinfo=UTC)
    assert decide([failed], now=monday)["dispatch"] is True
    assert decide([{**failed, "event": "workflow_dispatch"}], now=monday)["dispatch"] is False
    assert decide([{**failed, "status": "in_progress"}], now=monday)["dispatch"] is False

    ready = {**run(1), "createdAt": "2026-12-07T13:17:00Z", "week_start": "2026-11-30"}
    conflict = {**failed, "createdAt": "2026-12-07T13:42:00Z", "event": "workflow_dispatch"}
    result = decide([conflict, ready], now=monday)
    assert result["ready_run"] == ready
    assert result["dispatch"] is False
    assert result["issue"] is False


def test_already_published_receipt_is_healthy_for_only_its_week(tmp_path) -> None:
    receipt_run = {**run(0, uploaded=None), "createdAt": "2026-12-07T13:17:00Z"}
    receipt = tmp_path / str(receipt_run["databaseId"])
    receipt.mkdir()
    (receipt / "alerts-feed-status.json").write_text(
        '{"schema":"alerts-feed-status.v1","uploaded":true,'
        '"week_start":"2026-11-30","works":421,"reason":"already_published"}',
        encoding="utf-8",
    )
    monday = datetime(2026, 12, 7, 14, tzinfo=UTC)
    assert decide([receipt_run], now=monday, artifact_root=tmp_path)["reason"] == "healthy"
    next_monday = datetime(2026, 12, 14, 14, tzinfo=UTC)
    next_week = decide([receipt_run], now=next_monday, artifact_root=tmp_path)
    assert next_week["ready_run"] is None
    assert next_week["dispatch"] is True
