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
        "confidence": "low",
        "note": "Seabird ingestion.",
    },
    {
        "work_id": "W2",
        "plastic_related": "false",
        "plastic_tier": "",
        "decision_status": "complete",
        "confidence": "medium",
        "note": "Litter collision.",
    },
    {
        "work_id": "W3",
        "plastic_related": "",
        "plastic_tier": "",
        "decision_status": "adjudication_required",
        "confidence": "high",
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
    assert lc.agreement(LABELS, checks) == {
        "total": 3,
        "answered": 2,
        "key_match": 1,
        "blind_match": 1,
        "changed": 0,
        "rest_ok": 1,
    }


def test_to_check_skips_unflagged_and_puts_least_confident_first() -> None:
    rows = [
        {**LABELS[0], "confidence": "high", "needs_check": "yes"},
        {**LABELS[1], "confidence": "low", "needs_check": "yes"},
        {**LABELS[2], "confidence": "high", "needs_check": "no"},
    ]
    assert [r["work_id"] for r in lc.queue(rows, {}, "To check")] == ["W2", "W1"]
    assert lc.needs_check("medium", "W9", set())
    assert not lc.needs_check("high", "W9", set())
    assert lc.needs_check("high", "W9", {"W9"})


def test_changed_answer_keeps_blind_answer_and_reopens_rest(tmp_path: Path) -> None:
    path = tmp_path / "checks.csv"
    lc.save_check(path, "W2", owner_key="core", claude="not_related", rest_ok="yes", now=NOW)
    row = lc.save_check(path, "W2", owner_key="not_related", change=True, now=NOW)
    assert (row["owner_key"], row["first_key"]) == ("not_related", "core")
    assert row["changed_after_reveal"] == "yes"
    assert row["rest_ok"] == "", "the rest must be confirmed again"
    stats = lc.agreement(LABELS, lc.load_checks(path))
    assert (stats["key_match"], stats["blind_match"], stats["changed"]) == (1, 0, 1)
    back = lc.save_check(path, "W2", owner_key="core", change=True, now=NOW)
    assert back["changed_after_reveal"] == ""


def test_old_rows_without_first_key_load(tmp_path: Path) -> None:
    path = tmp_path / "checks.csv"
    path.write_text(
        "work_id,owner_key,claude_key,rest_ok,fix_note,checked_at\nW1,core,core,yes,,x\n",
        encoding="utf-8",
    )
    row = lc.load_checks(path)["W1"]
    assert (row["first_key"], row["changed_after_reveal"]) == ("core", "")


def test_merge_owner_answer_wins_and_pending_checks_block(tmp_path: Path) -> None:
    rows = [
        {**LABELS[0], "needs_check": "yes"},
        {**LABELS[1], "needs_check": "yes"},
        {**LABELS[2], "needs_check": "no"},
    ]
    redraft = {**LABELS[1], "plastic_related": "true", "plastic_tier": "core"}
    path = tmp_path / "checks.csv"
    lc.save_check(path, "W1", owner_key="core", claude="core", rest_ok="yes", now=NOW)
    with pytest.raises(ValueError, match="W2: flagged"):
        lc.merge_gold(rows, lc.load_checks(path), [redraft], ("work_id", "plastic_tier"))
    lc.save_check(path, "W2", owner_key="core", claude="not_related", rest_ok="yes", now=NOW)
    with pytest.raises(ValueError, match="W2: owner said core"):
        lc.merge_gold(rows, lc.load_checks(path), [], ("work_id",))
    merged = lc.merge_gold(rows, lc.load_checks(path), [redraft], ("work_id", "plastic_tier"))
    assert merged == [
        {"work_id": "W1", "plastic_tier": "core"},
        {"work_id": "W2", "plastic_tier": "core"},
        {"work_id": "W3", "plastic_tier": ""},
    ]


def test_real_redrafts_match_owner_answers() -> None:
    base = ROOT / "curation" / "annotations"
    checks = lc.load_checks(base / "claude_label_check_SC.csv")
    for row in lc.read_rows(base / "annotations_global_redraft_CL.csv"):
        assert checks[row["work_id"]]["owner_key"] == lc.claude_key(row)
        assert not row.get("abstract"), "abstracts are never saved"


def test_real_draft_file_is_valid() -> None:
    rows = lc.read_rows(ROOT / "curation" / "annotations" / "annotations_global_CL.csv")
    assert rows, "draft labels missing"
    draws = {row["work_id"] for row in lc.read_rows(ROOT / "curation" / "gold_global_draws_v1.csv")}
    for row in rows:
        assert row["work_id"] in draws
        assert lc.claude_key(row) in lc.KEY_OPTIONS
        assert row["confidence"] in ("high", "medium", "low")
        assert row["needs_check"] == (
            "yes" if row["confidence"] != "high" else row["needs_check"]
        ), "every low and medium label is checked"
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
        at.segmented_control(key="ans_W2").set_value("not_related").run()
        saved = lc.load_checks(checks)["W2"]
        assert (saved["owner_key"], saved["first_key"]) == ("not_related", "core")
        assert any("Changed after seeing" in c.value for c in at.caption)
        next(b for b in at.button if b.label == "Rest is right ✓").click().run()
        next(b for b in at.button if b.label == "↩ Back to last work").click().run()
        assert any("Opened W2" in c.value for c in at.caption)
        next(b for b in at.button if b.label == "Save fix").click().run()
        assert lc.load_checks(checks)["W2"]["rest_ok"] == "yes", "no note, so no change"
        at.text_input(key="note_W2").input("tag missing").run()
        next(b for b in at.button if b.label == "Save fix").click().run()
        assert lc.load_checks(checks)["W2"]["rest_ok"] == "no"
        at.selectbox(key="goto").set_value("W1").run()
        assert any("Opened W1" in c.value for c in at.caption)
        assert not at.exception
    finally:
        sys.argv = old


def test_merge_script_refuses_related_incidental(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "merge_claude_labels", ROOT / "scripts" / "merge_claude_labels.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    base = ROOT / "curation" / "annotations"
    rows = lc.read_rows(base / "annotations_global_CL.csv")
    row = next(r for r in rows if r["plastic_tier"] == "lifecycle_and_society")
    row["plastics_centrality"] = "incidental"
    labels = tmp_path / "cl.csv"
    with labels.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    redrafts = [r for r in lc.read_rows(base / "annotations_global_redraft_CL.csv")]
    redrafts = [r for r in redrafts if r["work_id"] != row["work_id"]]
    red = tmp_path / "red.csv"
    with red.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(redrafts)
    with pytest.raises(ValueError, match="centrality incidental"):
        module.build(
            labels,
            red,
            base / "claude_label_check_SC.csv",
            ROOT / "curation" / "gold_global_draws_v1.csv",
        )


def _load_merge_script():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "merge_claude_labels_ca", ROOT / "scripts" / "merge_claude_labels.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_ca_merge_fills_blank_pool_rows_only(tmp_path: Path) -> None:
    from atlas import gold_label_review as gl
    from atlas.nlp.annotation import ANNOTATION_FIELDS, LEGACY_ANNOTATION_FIELDS

    module = _load_merge_script()
    splits = tmp_path / "splits.csv"
    splits.write_text(
        "work_id,sample_role,split\nW1,pool,dev\nW2,pool,test\nW3,leak_test,test\n",
        encoding="utf-8",
    )
    sheet = tmp_path / "annotations_SC.csv"
    base = {field: "" for field in LEGACY_ANNOTATION_FIELDS}
    owner = {
        **base,
        "work_id": "W2",
        "split": "test",
        "sample_role": "pool",
        "annotator": "SC",
        "guide_version": "guide_v2",
        "plastic_related": "false",
        "decision_status": "complete",
    }
    with sheet.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, LEGACY_ANNOTATION_FIELDS, lineterminator="\r\n")
        writer.writeheader()
        writer.writerow({**base, "work_id": "W1", "split": "dev", "sample_role": "pool"})
        writer.writerow(owner)
        writer.writerow({**base, "work_id": "W3", "split": "test", "sample_role": "leak_test"})
    draft = {
        **{field: "" for field in ANNOTATION_FIELDS},
        "work_id": "W1",
        "split": "dev",
        "sample_role": "pool",
        "annotator": "CL",
        "guide_version": "guide_v2",
        "plastic_related": "true",
        "plastic_tier": "core",
        "ca_sampled": "yes",
        "study_type": "field_occurrence",
        "evidence_snippet": "plastic",
        "evidence_source": "title",
        "decision_status": "complete",
        "confidence": "high",
        "needs_check": "no",
    }
    labels = tmp_path / "cl.csv"

    def write_labels(rows: list[dict[str, str]]) -> None:
        with labels.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, list(draft), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    none = tmp_path / "none.csv"
    write_labels([draft])
    updates = module.build_ca(labels, none, none, splits, sheet)
    assert set(updates) == {"W1"} and updates["W1"]["annotator"] == "SC"
    for work_id, values in updates.items():
        gl.update_row(sheet, work_id, values)
    rows = {row["work_id"]: row for row in gl.read_rows(sheet)}
    assert rows["W1"]["plastic_tier"] == "core" and rows["W1"]["ca_sampled"] == "yes"
    assert rows["W2"]["decision_status"] == "complete", "owner row read in place"
    assert rows["W2"]["plastic_related"] == "false"
    with pytest.raises(ValueError, match="already labelled"):
        write_labels([{**draft, "work_id": "W2", "split": "test"}])
        module.build_ca(labels, none, none, splits, sheet)
    with pytest.raises(ValueError, match="not a California pool work"):
        write_labels([{**draft, "work_id": "W3", "split": "test"}])
        module.build_ca(labels, none, none, splits, sheet)
