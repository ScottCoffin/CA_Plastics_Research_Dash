from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from scripts.alerts_feed_skip import earlier_published_week, target_week


def test_target_week_uses_previous_monday_of_actual_start_time() -> None:
    assert target_week(datetime(2026, 12, 7, 13, 17, tzinfo=UTC)) == "2026-11-30"
    assert target_week(datetime(2026, 12, 8, 2, 1, tzinfo=UTC)) == "2026-11-30"


def test_skip_requires_success_and_exact_week(tmp_path: Path) -> None:
    run = {"databaseId": 45, "conclusion": "success"}
    folder = tmp_path / "45"
    folder.mkdir()
    artifact = folder / "alerts-feed-status.json"
    artifact.write_text(
        json.dumps(
            {
                "schema": "alerts-feed-status.v1",
                "uploaded": True,
                "week_start": "2026-11-30",
                "works": 421,
                "reason": "uploaded",
            }
        ),
        encoding="utf-8",
    )
    assert earlier_published_week([run], week_start="2026-11-30", artifact_root=tmp_path)
    assert earlier_published_week([run], week_start="2026-12-07", artifact_root=tmp_path) is None
    assert (
        earlier_published_week(
            [{**run, "conclusion": "failure"}], week_start="2026-11-30", artifact_root=tmp_path
        )
        is None
    )
