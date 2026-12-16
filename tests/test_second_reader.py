"""Offline tests for atlas.second_reader and scripts/bq_second_reader.py (BQ-G5)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from atlas import second_reader as sr

ROOT = Path(__file__).resolve().parent.parent


def _answers(**on: bool) -> dict[str, bool]:
    return {name: on.get(name, False) for name in sr.CRITERIA}


def test_sample_is_seeded_twenty_percent() -> None:
    ids = [f"W{i}" for i in range(350)]
    first = sr.sample_ids(ids)
    assert len(first) == 70
    assert first == sr.sample_ids(list(reversed(ids)))
    assert first == sorted(first)


@pytest.mark.parametrize(
    ("answers", "key"),
    [
        (_answers(cannot_decide=True, plastic_subject=True), "adjudicate"),
        (_answers(pollution_framed=True), "not_related"),
        (_answers(plastic_subject=True, pollution_framed=True, chemicals_framed=True), "core"),
        (_answers(plastic_subject=True, chemicals_framed=True), "chemicals-in-plastics"),
        (_answers(plastic_subject=True, material_or_waste_framed=True), "lifecycle_and_society"),
        (_answers(plastic_subject=True), "not_related"),
    ],
)
def test_derive_key_precedence(answers: dict[str, bool], key: str) -> None:
    assert sr.derive_key(answers) == key


def test_parse_is_strict() -> None:
    good = {"id": "W1", **_answers(plastic_subject=True), "reason": "x"}
    payload = {
        "labels": [
            good,
            {"id": "W2", **_answers(), "plastic_subject": "yes", "reason": "x"},
            {"id": "W9", **_answers(), "reason": "unknown id"},
            {"id": "W3", **_answers(), "reason": "a"},
            {"id": "W3", **_answers(), "reason": "duplicate"},
        ]
    }
    assert list(sr.parse_items(payload, {"W1", "W2", "W3"})) == ["W1"]
    assert sr.parse_items(None, {"W1"}) == {}
    assert sr.parse_items({"labels": "no"}, {"W1"}) == {}


def test_read_all_reruns_missing_items_then_counts_errors() -> None:
    works = [{"work_id": f"W{i}", "title": "t", "abstract": "a"} for i in range(3)]
    calls: list[str] = []

    def runner(prompt: str, schema: dict) -> dict:
        calls.append(prompt)
        assert "pollution_framed" in prompt and schema["required"] == ["labels"]
        if len(calls) == 1:
            raise RuntimeError("network")
        labels = []
        if '"W0"' in prompt:
            labels.append({"id": "W0", **_answers(plastic_subject=True, pollution_framed=True)})
        if '"W1"' in prompt and len(calls) >= 3:
            labels.append({"id": "W1", **_answers()})
        return {"labels": [{**label, "reason": "r"} for label in labels]}

    results = sr.read_all(works, runner, batch_size=3, max_attempts=4)
    assert results["W0"]["second_key"] == "core" and results["W0"]["attempts"] == 2
    assert results["W1"]["status"] == "ok" and results["W1"]["attempts"] == 3
    assert results["W2"]["status"] == "extraction_error" and results["W2"]["attempts"] == 4
    assert results["W2"]["second_key"] == ""


def test_kappa_and_report() -> None:
    assert sr.cohen_kappa(["a", "b", "a", "b"], ["a", "b", "a", "b"]) == 1.0
    assert sr.cohen_kappa(["a", "a"], ["a", "a"]) is None
    assert sr.cohen_kappa([], []) is None
    pairs = [
        ("core", "core"),
        ("core", "lifecycle_and_society"),
        ("not_related", "not_related"),
        ("lifecycle_and_society", "not_related"),
        ("adjudicate", "core"),
    ]
    report = sr.agreement_report(pairs)
    assert report["pairs"] == 5 and report["adjudicate_left_out"] == 1
    assert (report["relevance"]["n"], report["relevance"]["agree"]) == (4, 3)
    assert (report["key"]["n"], report["key"]["agree"]) == (4, 2)
    assert (report["tier"]["n"], report["tier"]["agree"]) == (2, 1)
    assert report["confusion"]["core -> lifecycle_and_society"] == 1


def _script():
    spec = importlib.util.spec_from_file_location(
        "bq_second_reader", ROOT / "scripts" / "bq_second_reader.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_written_rows_keep_no_reasons_and_report_renders(tmp_path: Path) -> None:
    mod = _script()
    out = tmp_path / "second.csv"
    mod.write_rows(
        out,
        {
            "W1": {
                "work_id": "W1",
                **_answers(plastic_subject=True, pollution_framed=True),
                "second_key": "core",
                "status": "ok",
                "attempts": 1,
                "model": "m",
                "run_at": "t",
            }
        },
    )
    text = out.read_text(encoding="utf-8")
    assert text.splitlines()[0] == ",".join(sr.OUTPUT_FIELDS)
    assert "reason" not in text and ",true,true,false," in text
    gold = {
        "W1": {
            "work_id": "W1",
            "decision_status": "complete",
            "plastic_related": "true",
            "plastic_tier": "core",
        }
    }
    second = mod.read_existing(out)
    drafts = [
        {
            "work_id": "W1",
            "plastic_related": "true",
            "plastic_tier": "core",
            "decision_status": "complete",
        }
    ]
    checks = {"W1": {"first_key": "core"}}
    report = mod.render_report(gold, second, drafts, checks)
    assert "Owner's blind first answer" in report and "extraction_error 0" in report


def test_committed_report_is_current_when_present() -> None:
    if not (ROOT / "curation" / "second_reader_global_v1.csv").exists():
        pytest.skip("second reader not run yet")
    assert _script().main(["report", "--check"]) == 0
