"""Checks that the cloud watchdog monitors the weekly research updates feed."""

from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
WATCHDOG_PATH = REPO / ".github" / "workflows" / "watchdog.yml"
ALERTS_PATH = REPO / ".github" / "workflows" / "alerts_weekly.yml"


def test_watchdog_monitors_weekly_alert_feed() -> None:
    workflow_text = WATCHDOG_PATH.read_text(encoding="utf-8")
    workflow = yaml.safe_load(workflow_text)
    jobs = workflow["jobs"]

    assert "alerts-feed" in jobs
    alerts_feed = jobs["alerts-feed"]
    assert alerts_feed["permissions"] == {
        "actions": "write",
        "contents": "read",
        "issues": "write",
    }
    assert alerts_feed["steps"][0]["uses"] == "actions/checkout@v7"

    alerts_script = "\n".join(step.get("run", "") for step in alerts_feed["steps"])
    assert "scripts/alerts_feed_health.py" in alerts_script
    assert "run download" in alerts_script
    assert "Research updates: weekly feed needs attention" in alerts_script
    assert {"cron": "47 13 * * 1"} in workflow[True]["schedule"]  # PyYAML parses `on` as true.

    pages_job = jobs["watchdog"]
    assert pages_job["name"] == "Recover a missed Pages build"
    assert pages_job["if"] == "github.event.schedule != '47 13 * * 1'"
    pages_script = "\n".join(step.get("run", "") for step in pages_job["steps"])
    assert 'workflow="build_deploy.yml"' in pages_script

    assert "funding-feed" in jobs
    funding_script = "\n".join(step.get("run", "") for step in jobs["funding-feed"]["steps"])
    assert 'workflow="funding_weekly.yml"' in funding_script
    assert "age_hours < 192" in funding_script
    assert '"in_progress" || "$status" == "queued"' in funding_script


def test_weekly_feed_always_uploads_status_artifact() -> None:
    workflow_text = ALERTS_PATH.read_text(encoding="utf-8")
    workflow = yaml.safe_load(workflow_text)
    steps = workflow["jobs"]["feed"]["steps"]
    artifact = next(
        step for step in steps if step.get("with", {}).get("name") == "alerts-feed-status"
    )
    assert artifact["if"] == "always()"
    assert artifact["uses"].startswith("actions/upload-artifact@v")
    assert artifact["with"]["retention-days"] == 35
    assert "no_openalex_secret" in workflow_text
