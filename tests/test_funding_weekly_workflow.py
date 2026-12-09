"""Checks the weekly cloud workflow for the federal funding feed."""

from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = REPO / ".github" / "workflows" / "funding_weekly.yml"


def test_funding_weekly_workflow_is_scheduled_and_least_privilege() -> None:
    workflow_text = WORKFLOW_PATH.read_text(encoding="utf-8")
    workflow = yaml.safe_load(workflow_text)

    assert workflow[True]["schedule"] == [{"cron": "23 9 * * 2"}]
    assert "workflow_dispatch" in workflow[True]
    assert workflow["permissions"] == {"contents": "write", "issues": "write"}
    assert workflow["concurrency"] == {
        "group": "funding-weekly",
        "cancel-in-progress": False,
    }


def test_funding_weekly_only_commits_checked_feed_and_reports_failure() -> None:
    workflow_text = WORKFLOW_PATH.read_text(encoding="utf-8")
    workflow = yaml.safe_load(workflow_text)
    steps = workflow["jobs"]["refresh"]["steps"]
    build_step = next(
        step for step in steps if step["name"] == "Fetch, check, and install the feed"
    )
    commit_step = next(step for step in steps if step["name"] == "Commit the checked funding feed")
    issue_step = next(step for step in steps if step["name"] == "Report failed funding feed")

    assert '--live --out "$temporary_output"' in build_step["run"]
    assert "python -m json.tool" in build_step["run"]
    assert 'cmp --silent "$temporary_output" "$OUTPUT_PATH"' in build_step["run"]
    assert 'path="site/data/global/funding_calls.json"' in commit_step["run"]
    assert 'git add -- "$path"' in commit_step["run"]
    assert "chore: weekly federal funding calls" in commit_step["run"]
    assert "git rebase FETCH_HEAD" in commit_step["run"]
    assert issue_step["if"] == "failure()"
    assert 'issue_title="Funding feed: must-catch call missing"' in issue_step["run"]
    assert 'gh -R "$REPOSITORY" issue list' in issue_step["run"]
    assert 'gh -R "$REPOSITORY" issue comment' in issue_step["run"]
    assert 'gh -R "$REPOSITORY" issue create' in issue_step["run"]


def test_feed_step_seeds_the_previous_feed_so_first_seen_survives() -> None:
    text = WORKFLOW_PATH.read_text(encoding="utf-8")
    seed = text.index('cp "$OUTPUT_PATH" "$temporary_output"')
    build = text.index("python scripts/build_federal_calls.py --live")
    assert seed < build
