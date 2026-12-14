"""Weekday rules of scheduled workflows that GitHub starts many hours late."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github/workflows"


def _offset(name: str) -> str:
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    [offset] = re.findall(r"date -u -d '(-\d+ minutes)' \+%u", text)
    return offset


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="needs GNU date, as on the runner")
@pytest.mark.parametrize(
    ("name", "start", "weekday"),
    [
        # Cron 10:17. Real starts: Saturday's run on Sunday 02:01, Sunday's run on Monday 01:56.
        ("ingest_works.yml", "2026-12-13 02:01", "6"),
        ("ingest_works.yml", "2026-12-14 01:56", "7"),
        ("ingest_works.yml", "2026-12-13 10:17", "7"),
        # Cron 04:40. Real start: Monday's run at 21:34, which was once read as Tuesday.
        ("author_metrics_daily.yml", "2026-12-14 21:34", "1"),
        ("author_metrics_daily.yml", "2026-12-15 04:40", "2"),
        ("author_metrics_daily.yml", "2026-12-16 02:10", "2"),
    ],
)
def test_late_run_belongs_to_its_scheduled_day(name, start, weekday):
    command = ["date", "-u", "-d", f"{start} UTC {_offset(name)}", "+%u"]
    assert subprocess.run(command, capture_output=True, text=True).stdout.strip() == weekday


@pytest.mark.parametrize("name", ["ingest_works.yml", "author_metrics_daily.yml"])
def test_offset_equals_the_cron_time(name):
    workflow = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    minute, hour = workflow[True]["schedule"][0]["cron"].split()[:2]
    assert _offset(name) == f"-{int(hour) * 60 + int(minute)} minutes"


def test_watchdog_asks_for_the_papers_before_the_wednesday_release():
    text = (WORKFLOWS / "watchdog.yml").read_text(encoding="utf-8")
    assert 'if [[ "$(date -u +%u)" == [23] ]]; then fetch_papers=true; fi' in text
    assert '-f fetch_papers="$fetch_papers"' in text
