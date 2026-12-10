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


def test_national_awards_job_is_independent_bounded_and_commits_only_checked_files() -> None:
    workflow = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    job = workflow["jobs"]["national"]
    steps = {step["name"]: step for step in job["steps"]}

    sweep = steps["Sweep and validate national awards"]["run"]
    assert 'run_sweep scripts/ingest_usaspending.py "$usa_cap" "$sweep_mode"' in sweep
    assert 'run_sweep scripts/ingest_nih_reporter.py "$nih_cap" "$sweep_mode"' in sweep
    assert 'run_sweep scripts/ingest_nsf_awards.py "$nsf_cap" "$sweep_mode"' in sweep
    assert "usa_cap=400" in sweep and "nih_cap=250" in sweep and "nsf_cap=1800" in sweep
    assert "usa_cap=60" in sweep and "nih_cap=40" in sweep and "nsf_cap=300" in sweep
    assert steps["Sweep and validate national awards"]["env"]["NATIONAL_MODE"] == (
        "${{ github.event.inputs.national_mode || 'incremental' }}"
    )
    assert '--carry-forward "$temporary_output"' in sweep
    assert "--window-start-fy 2013" in sweep
    assert "${{" not in sweep
    assert '"$status" == "partial"' in sweep
    assert '"$status" == "deferred"' in sweep
    assert "scripts/build_national_relevance_queue.py" in sweep
    assert 'cp "$output_path" "$temporary_output"' in sweep
    assert 'python -m json.tool "$temporary_output"' in sweep

    notify = steps["Notify owner about queued relevance reviews"]
    assert "env.queue_added != '0'" == notify["if"]
    assert "Funding: national awards to review" in notify["run"]
    assert "There are $pending pending awards" in notify["run"]
    assert (
        "py -3.14 -m streamlit run scripts/review_grant_relevance_app.py -- --grants"
        in notify["run"]
    )

    module_step = steps["Rebuild and check national scope modules"]["run"]
    assert (
        'cp "$RUNNER_TEMP/funding_awards.json" site/data/global/funding_awards.json' in module_step
    )
    assert "python scripts/build_scope_modules.py" in module_step
    assert "python scripts/build_scope_modules.py --check" in module_step
    assert "python scripts/build_region_routes.py" in module_step
    assert "python scripts/build_region_routes.py --check" in module_step
    # Module presence feeds the profile registry copy too (site/assets/region-data).
    assert "python scripts/build_region_profiles.py --check" in module_step
    assert (
        list(steps).index("Sweep and validate national awards")
        < list(steps).index("Rebuild and check national scope modules")
        < list(steps).index("Commit checked awards and review queue")
        < list(steps).index("Notify owner about queued relevance reviews")
    )

    commit = steps["Commit checked awards and review queue"]["run"]
    assert 'git add -- "$output_path" curation/grant_relevance.csv' in commit
    assert "site/data/united-states/modules/funding.json" in commit
    assert "site/data/global/regions.json" in commit
    assert "framework/src/components/region_registry.js" in commit
    assert "worker/src/regions.generated.ts" in commit
    assert "src/atlas/regions/hosting_sizes.json" in commit
    assert "site/assets/region-data/region_registry.js" in commit
    assert "git rebase FETCH_HEAD" in commit
    assert "site/data/global/funding_calls.json" not in commit
    failure = steps["Report failed national awards feed"]
    assert failure["if"] == "failure()"
    assert 'issue_title="Funding feed: national awards sweep failed"' in failure["run"]
    assert "needs:" not in job


def test_national_dispatch_exposes_incremental_and_backfill_modes() -> None:
    workflow = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    dispatch = workflow[True]["workflow_dispatch"]
    mode = dispatch["inputs"]["national_mode"]
    assert mode["type"] == "choice"
    assert mode["default"] == "incremental"
    assert mode["options"] == ["incremental", "backfill"]
    assert workflow["jobs"]["national"]["timeout-minutes"] >= 60


def test_review_issue_refresh_matches_the_run_window() -> None:
    workflow = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    steps = {step["name"]: step for step in workflow["jobs"]["national"]["steps"]}
    notify = steps["Notify owner about queued relevance reviews"]
    mode = "${{ github.event.inputs.national_mode || 'incremental' }}"
    assert notify["env"]["NATIONAL_MODE"] == mode
    run = notify["run"]
    assert 'refresh_flag="--backfill"; usa_cap=400; nih_cap=250; nsf_cap=1800' in run
    assert 'refresh_flag="--incremental"; usa_cap=60; nih_cap=40; nsf_cap=300' in run
    assert "ingest_nsf_awards.py $refresh_flag --scope national --max-requests $nsf_cap" in run
