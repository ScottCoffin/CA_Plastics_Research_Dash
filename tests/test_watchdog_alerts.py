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
    assert workflow["permissions"]["actions"] == "read"
    assert workflow[True]["schedule"] == [
        {"cron": "17 17 * * 0"},
        {"cron": "17 21 * * 0"},
        {"cron": "17 1 * * 1"},
        {"cron": "17 5 * * 1"},
        {"cron": "17 9 * * 1"},
        {"cron": "17 13 * * 1"},
    ]
    prior = next(
        step for step in steps if step.get("name") == "Check for an earlier published week"
    )
    assert "scripts/alerts_feed_skip.py" in prior["run"]
    assert "run download" in prior["run"]
    assert (
        "steps.prior.outputs.skip != 'true'"
        in next(step for step in steps if step.get("name") == "Build the alert week")["if"]
    )


def test_watchdog_recovers_author_metrics_and_keeps_release_window() -> None:
    workflow = yaml.safe_load(WATCHDOG_PATH.read_text(encoding="utf-8"))
    jobs = workflow["jobs"]
    author = jobs["author-metrics"]
    run = "\n".join(step.get("run", "") for step in author["steps"])
    assert 'workflow="author_metrics_daily.yml"' in run
    assert "age_hours" in run and "30" in run
    assert '"in_progress" || "$status" == "queued"' in run
    assert 'workflow run "$workflow" --ref "$DEFAULT_BRANCH"' in run
    release = "\n".join(step.get("run", "") for step in jobs["weekly-country-release"]["steps"])
    assert "8 * 86400" in release
    assert "global_release_weekly.yml" not in run
