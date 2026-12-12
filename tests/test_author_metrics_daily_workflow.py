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
    assert "--or-seed" in steps["Restore private inputs and caches"]["run"]
    assert "--authors-from partition" in steps["Fetch author metrics"]["run"]
    assert "--basic-first --smallest-region-first" in steps["Fetch author metrics"]["run"]
    assert "GLOBAL_R2_SECRET_ACCESS_KEY" not in steps["Fetch author metrics"].get("env", {})
    assert "OPENALEX_API_KEY" not in steps["Upload caches"].get("env", {})
    assert steps["Alert on failure"]["if"] == "failure()"
    # New papers come before the restore, so that the same run completes the authors they bring.
    names = list(steps)
    papers = steps["Fetch weekly paper changes"]
    assert names.index("Fetch weekly paper changes") < names.index(
        "Restore private inputs and caches"
    )
    assert '"$(date -u +%u)" != 2' in papers["run"] and "--requested 2000" in papers["run"]
