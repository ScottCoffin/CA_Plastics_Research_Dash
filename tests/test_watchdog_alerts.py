"""Checks that the cloud watchdog monitors the weekly research updates feed."""

from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
WATCHDOG_PATH = REPO / ".github" / "workflows" / "watchdog.yml"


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

    alerts_script = "\n".join(step.get("run", "") for step in alerts_feed["steps"])
    assert 'workflow="alerts_weekly.yml"' in alerts_script
    assert "7 * 24 + 6" in alerts_script
    assert "Research updates: weekly feed needs attention" in alerts_script

    pages_job = jobs["watchdog"]
    assert pages_job["name"] == "Recover a missed Pages build"
    pages_script = "\n".join(step.get("run", "") for step in pages_job["steps"])
    assert 'workflow="build_deploy.yml"' in pages_script
