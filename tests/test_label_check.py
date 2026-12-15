"""Offline tests for atlas.label_check and scripts/review_claude_labels_app.py (H39 pilot).

Every file lives in tmp_path; the real curation files are never written.
"""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path

import pytest

from atlas import label_check as lc

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "scripts" / "review_claude_labels_app.py"
NOW = datetime(2026, 12, 15, tzinfo=UTC)

LABELS = [
    {
        "work_id": "W1",
        "plastic_related": "true",
        "plastic_tier": "core",
        "decision_status": "complete",
        "confidence": "high",
        "note": "Seabird ingestion.",
    },
    {
        "work_id": "W2",
        "plastic_related": "false",
        "plastic_tier": "",
        "decision_status": "complete",
        "confidence": "low",
        "note": "Litter collision.",
    },
    {
        "work_id": "W3",
        "plastic_related": "",
        "plastic_tier": "",
        "decision_status": "adjudication_required",
        "confidence": "low",
        "note": "Notice.",
    },
]


def test_claude_key_folds_relevance_tier_and_adjudication() -> None:
    assert [lc.claude_key(row) for row in LABELS] == ["core", "not_related", "adjudicate"]


def test_blind_answer_is_kept_and_later_fields_update(tmp_path: Path) -> None:
    path = tmp_path / "checks.csv"
    lc.save_check(path, "W1", owner_key="lifecycle_and_society", claude="core", now=NOW)
    row = lc.save_check(path, "W1", owner_key="core", rest_ok="no", fix_note=" tags ", now=NOW)
    assert row["owner_key"] == "lifecycle_and_society"
    assert row["claude_key"] == "core"
    assert (row["rest_ok"], row["fix_note"]) == ("no", "tags")
    with path.open(encoding="utf-8", newline="") as handle:
        assert list(csv.DictReader(handle))[0]["checked_at"] == "2026-12-15T00:00:00Z"


def test_save_rejects_unknown_values(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        lc.save_check(tmp_path / "c.csv", "W1", owner_key="maybe")
    with pytest.raises(ValueError):
        lc.save_check(tmp_path / "c.csv", "W1", rest_ok="sure")


def test_queue_views_and_agreement(tmp_path: Path) -> None:
    path = tmp_path / "checks.csv"
    lc.save_check(path, "W1", owner_key="core", claude="core", rest_ok="yes", now=NOW)
    lc.save_check(path, "W2", owner_key="core", claude="not_related", now=NOW)
    checks = lc.load_checks(path)
    assert [r["work_id"] for r in lc.queue(LABELS, checks, "To check")] == ["W2", "W3"]
    assert [r["work_id"] for r in lc.queue(LABELS, checks, "Disagreements")] == ["W2"]
    assert len(lc.queue(LABELS, checks, "All")) == 3
    assert lc.agreement(LABELS, checks) == {"total": 3, "answered": 2, "key_match": 1, "rest_ok": 1}


def test_real_draft_file_is_valid() -> None:
    rows = lc.read_rows(ROOT / "curation" / "annotations" / "annotations_global_CL.csv")
    assert rows, "draft labels missing"
    draws = {row["work_id"] for row in lc.read_rows(ROOT / "curation" / "gold_global_draws_v1.csv")}
    for row in rows:
        assert row["work_id"] in draws
        assert lc.claude_key(row) in lc.KEY_OPTIONS
        assert row["confidence"] in ("high", "medium", "low")
        assert not row.get("abstract"), "abstracts are never saved"


def test_app_blind_then_reveal_saves_each_click(tmp_path: Path) -> None:
    pytest.importorskip("streamlit")
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    from streamlit.testing.v1 import AppTest

    labels = tmp_path / "labels.csv"
    fields = [*LABELS[0].keys()]
    with labels.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(LABELS)
    works = tmp_path / "works.parquet"
    pq.write_table(
        pa.table({"work_id": ["W1", "W2", "W3"], "title": ["Plastic in birds", "Clover", "EoC"]}),
        works,
    )
    checks = tmp_path / "checks.csv"
    args = [
        "--labels",
        str(labels),
        "--checks",
        str(checks),
        "--works",
        str(works),
        "--pages",
        str(tmp_path / "none"),
    ]
    at = AppTest.from_file(str(APP), default_timeout=30)
    import sys

    old = sys.argv
    sys.argv = [str(APP), *args]
    try:
        at.run()
        assert not at.exception
        assert not any("Seabird" in c.value for c in at.caption), "draft hidden before answer"
        next(b for b in at.button if b.label == "core").click().run()
        assert lc.load_checks(checks)["W1"]["owner_key"] == "core"
        assert any("Match" in s.value for s in at.success)
        next(b for b in at.button if b.label == "Rest is right ✓").click().run()
        assert lc.load_checks(checks)["W1"]["rest_ok"] == "yes"
        next(b for b in at.button if b.label == "core").click().run()
        assert any("differ" in w.value for w in at.warning)
        next(b for b in at.button if b.label == "Save fix").click().run()
        assert lc.load_checks(checks)["W2"].get("rest_ok", "") == ""
        assert any("Write what to change" in w.value for w in at.warning)
    finally:
        sys.argv = old
