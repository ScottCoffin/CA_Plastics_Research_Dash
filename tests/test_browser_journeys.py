"""Browser-free checks for the browser journey report and CI wiring."""

from pathlib import Path

import yaml

from scripts.check_browser_journeys import JOURNEYS, build_url, passed, result_table


def test_build_url_keeps_query_and_fragment() -> None:
    assert build_url("http://127.0.0.1:8765", "/california/authors#author=abc") == (
        "http://127.0.0.1:8765/california/authors#author=abc"
    )


def test_result_table_orders_and_marks_missing_journeys_failed() -> None:
    rows = result_table([{"journey": "Filter", "passed": True, "detail": "changed"}])
    assert [row["journey"] for row in rows] == list(JOURNEYS)
    assert rows[1]["detail"] == "changed"
    assert not rows[0]["passed"]
    assert not passed(rows)


def test_all_journeys_must_pass() -> None:
    rows = [{"journey": name, "passed": True} for name in JOURNEYS]
    assert passed(rows)
    rows[-1]["passed"] = False
    assert not passed(rows)


def test_workflow_runs_browser_journeys_after_axe_and_server_start() -> None:
    root = Path(__file__).resolve().parents[1]
    workflow = yaml.safe_load((root / ".github/workflows/a11y.yml").read_text())
    steps = workflow["jobs"]["audit"]["steps"]
    names = [step.get("name") for step in steps]
    journey_index = names.index("Run blocking browser journeys")
    assert names.index("Run axe accessibility audit") < journey_index
    assert names.index("Start local server for Lighthouse") < journey_index
    assert "python scripts/check_browser_journeys.py" in steps[journey_index]["run"]
    artifact = next(step for step in steps if step.get("name") == "Upload audit reports")
    assert "scratch/journeys.json" in artifact["with"]["path"]
    assert "scratch/journey-shots/*.png" in artifact["with"]["path"]
