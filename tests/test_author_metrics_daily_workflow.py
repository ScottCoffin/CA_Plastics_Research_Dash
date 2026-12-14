from pathlib import Path

import yaml


def test_daily_author_upkeep_workflow():
    path = Path(__file__).resolve().parents[1] / ".github/workflows/author_metrics_daily.yml"
    workflow = yaml.safe_load(path.read_text())
    assert workflow[True]["schedule"] == [{"cron": "40 4 * * *"}]
    assert workflow["permissions"] == {"contents": "read", "issues": "write"}
    assert workflow["concurrency"] == {"group": "global-refresh", "cancel-in-progress": False}
    job = workflow["jobs"]["upkeep"]
    assert job["timeout-minutes"] == 150
    steps = {step["name"]: step for step in job["steps"]}
    # 280 minutes = the 04:40 cron time; "4 hours 40 minutes ago" moved Monday evening to Tuesday.
    assert "date -u -d '-280 minutes' +%u" in steps["Determine schedule day"]["run"]
    assert "day=\"$(date -u -d '4 hours" not in steps["Determine schedule day"]["run"]
    assert steps["Determine schedule day"]["env"]["EVENT_NAME"] == "${{ github.event_name }}"
    assert "--or-seed" in steps["Restore private inputs and caches"]["run"]
    assert "--authors-from partition" in steps["Fetch author metrics"]["run"]
    assert "--basic-first --smallest-region-first" in steps["Fetch author metrics"]["run"]
    assert "GLOBAL_R2_SECRET_ACCESS_KEY" not in steps["Fetch author metrics"].get("env", {})
    assert "OPENALEX_API_KEY" not in steps["Upload caches"].get("env", {})
    assert steps["Alert on failure"]["if"] == "failure() || steps.sweep.outcome == 'failure'"
    assert steps["Close recovered alert"]["if"] == ("success() && steps.sweep.outcome != 'failure'")
    assert steps["Fail job after sweep alert"]["if"] == "steps.sweep.outcome == 'failure'"
    assert steps["Fail job after sweep alert"]["run"] == "exit 1"
    # New papers come before the restore, so that the same run completes the authors they bring.
    names = list(steps)
    papers = steps["Fetch weekly paper changes"]
    assert names.index("Fetch weekly paper changes") < names.index(
        "Restore private inputs and caches"
    )
    assert '"$SCHEDULE_DAY" != 2' in papers["run"] and "--requested 2000" in papers["run"]
    sweep = steps["Sweep older paper dates"]
    assert names.index("Fetch weekly paper changes") < names.index("Sweep older paper dates")
    assert names.index("Sweep older paper dates") < names.index("Restore private inputs and caches")
    assert sweep["continue-on-error"] is True
    assert sweep["env"]["SWEEP"] == "${{ inputs.sweep }}"
    assert "--requested 2500" in sweep["run"]
    assert "--sweep --max-credits" in sweep["run"]
    assert '"$day" == 2 || "$day" == 3' in sweep["run"]
    assert 'day="$SCHEDULE_DAY"' in sweep["run"]
    assert workflow[True]["workflow_dispatch"]["inputs"]["sweep"]["default"] is False
