"""Check the shared install step in the selected weekly workflows."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "bffp_roster_weekly.yml": {"refresh": "roster"},
    "funding_weekly.yml": {"refresh": "package", "national": "package"},
    "network_null_weekly.yml": {"null-model": "dev"},
    "source_watch_s7_6.yml": {"check": "fixture"},
    "weekly_digest.yml": {"digest": "package"},
}


def test_setup_atlas_preserves_locked_install_sets() -> None:
    action = yaml.safe_load((ROOT / ".github/actions/setup-atlas/action.yml").read_text())
    assert set(action["inputs"]) == {"python-version", "extras", "node"}
    steps = action["runs"]["steps"]
    assert steps[0]["uses"] == "actions/setup-python@v7"
    assert steps[0]["with"]["cache"] == "pip"
    assert "requirements/lock.txt" in steps[0]["with"]["cache-dependency-path"]
    install = steps[-1]["run"]
    for arguments in ("-e .", "-e '.[dev]'", "pytest pyyaml", "PyYAML playwright==1.65.2"):
        assert f"-c requirements/lock.txt {arguments}" in install

    for filename, jobs in EXPECTED.items():
        workflow = yaml.safe_load((ROOT / ".github/workflows" / filename).read_text())
        for job_name, install_set in jobs.items():
            steps = workflow["jobs"][job_name]["steps"]
            shared = [step for step in steps if step.get("uses") == "./.github/actions/setup-atlas"]
            assert len(shared) == 1
            assert shared[0]["with"] == {"python-version": "3.11", "extras": install_set}
            assert not any(step.get("uses") == "actions/setup-python@v7" for step in steps)
