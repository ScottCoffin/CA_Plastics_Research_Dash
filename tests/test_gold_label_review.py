"""Offline tests for the gold-label review logic (atlas.gold_label_review). No Streamlit."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from atlas import gold_label_review as gl
from atlas.nlp.annotation import (
    _SAMPLING,
    _SOURCES,
    _TIERS,
    ANNOTATION_FIELDS,
    DOMAIN_TAGS,
    EXPERIMENTAL_DOMAIN_TAGS,
    LABEL_FIELDS,
    LEGACY_ANNOTATION_FIELDS,
    LENS_VALUES,
    ORIGIN_VALUES,
    PLASTICS_CENTRALITY_VALUES,
    import_annotations,
)

ROOT = Path(__file__).resolve().parent.parent

SPLITS = [
    {"work_id": "W1", "sample_role": "pool", "split": "train"},
    {"work_id": "W2", "sample_role": "pool", "split": "dev"},
    {"work_id": "W3", "sample_role": "leak_test", "split": "test"},
    {"work_id": "W4", "sample_role": "pool", "split": "test"},
    {"work_id": "W5", "sample_role": "pool", "split": "train"},
]
WORKS = {
    row["work_id"]: {
        "work_id": row["work_id"],
        "title": f"Title {row['work_id']}",
        "abstract": f"Abstract for {row['work_id']}",
        "year": 2020,
    }
    for row in SPLITS
}
COMPLETE_FORM: dict[str, Any] = {
    "plastic_related": "true",
    "plastic_tier": "core",
    "ca_sampled": "yes",
    "study_type": "field_occurrence",
    "domain_tags": ["occurrence_and_monitoring", "wastewater_and_treatment"],
    "evidence_snippet": "microplastics were collected",
    "evidence_source": "abstract",
}


def _sheet(tmp_path: Path, name: str = "annotations_SC.csv") -> Path:
    path = tmp_path / "annotations" / name
    assert gl.ensure_sheet(path, SPLITS, WORKS) is True
    return path


def _raw_records(path: Path) -> list[str]:
    """Each data line of the sheet as raw text, to check byte-for-byte preservation."""
    return path.read_bytes().decode("utf-8").splitlines(keepends=True)


def test_sheet_is_created_only_when_missing(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    before = path.read_bytes()
    assert before.startswith(b"\xef\xbb\xbf")  # export_templates writes a UTF-8 BOM
    rows = gl.read_rows(path)
    assert [row["work_id"] for row in rows] == ["W1", "W2", "W3", "W4", "W5"]  # test included
    assert {row["guide_version"] for row in rows} == {"guide_v2"}
    assert {row["annotator"] for row in rows} == {"SC"}
    assert all(row["abstract"] == "" for row in rows)  # abstracts stay in the parquet
    assert rows[0]["title"] == "Title W1"
    assert gl.ensure_sheet(path, SPLITS, WORKS) is False
    assert path.read_bytes() == before


def test_sheet_creation_fails_loudly_when_metadata_is_missing(tmp_path: Path) -> None:
    works = {key: value for key, value in WORKS.items() if key != "W3"}
    path = tmp_path / "annotations_SC.csv"
    with pytest.raises(ValueError, match="1 split work"):
        gl.ensure_sheet(path, SPLITS, works)
    assert not path.exists()


def test_row_update_leaves_other_rows_byte_identical(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    before = _raw_records(path)
    gl.update_row(path, "W4", {"plastic_related": "false", "decision_status": "complete"})
    after = _raw_records(path)
    assert len(before) == len(after)
    changed = [i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b]
    assert len(changed) == 1
    assert after[changed[0]].startswith("W4,")
    assert after[changed[0]].endswith("\r\n") or after[changed[0]].endswith("\n")
    assert gl.read_rows(path)[3]["plastic_related"] == "false"


def test_update_rejects_unknown_field_and_unknown_work(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    with pytest.raises(KeyError):
        gl.update_row(path, "W1", {"not_a_field": "x"})
    with pytest.raises(KeyError):
        gl.update_row(path, "W999", {"plastic_related": "true"})


def test_missing_study_type_is_rejected(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    form = {**COMPLETE_FORM, "study_type": None}
    with pytest.raises(ValueError, match="missing study_type for W1"):
        gl.save_decision(path, "W1", form, "complete", gl.split_index(SPLITS))
    assert gl.read_rows(path)[0]["decision_status"] == ""


def test_tier_with_plastic_related_false_is_rejected(tmp_path: Path) -> None:
    # The view never sends a tier for a negative work, so the rule is tested on the
    # validator directly with a tier that a hand-edited sheet could contain.
    path = _sheet(tmp_path)
    rows = gl.read_rows(path)
    row = {**rows[0], "plastic_related": "false", "plastic_tier": "core", "ca_sampled": "no"}
    row.update(study_type="policy_social", decision_status="complete")
    with pytest.raises(ValueError, match="cannot have a plastic_tier"):
        gl.validate_row(row, gl.split_index(SPLITS))


def test_form_mapping_clears_tier_and_tags_for_negative_work() -> None:
    form = {**COMPLETE_FORM, "plastic_related": "false"}
    values = gl.values_from_form(form, "complete")
    assert values["plastic_tier"] == ""
    assert values["domain_tags"] == ""
    assert values["plastic_related"] == "false"


def test_adjudication_hold_clears_labels_and_keeps_evidence() -> None:
    values = gl.values_from_form(COMPLETE_FORM, "adjudication_required")
    assert {values[f] for f in LABEL_FIELDS} == {""}
    assert values["domain_tags"] == ""
    assert values["evidence_snippet"] == "microplastics were collected"
    assert values["decision_status"] == "adjudication_required"


def test_adjudication_hold_without_evidence_is_rejected(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    form = {**COMPLETE_FORM, "evidence_snippet": "", "evidence_source": ""}
    with pytest.raises(ValueError, match="needs evidence or a decision note"):
        gl.save_decision(path, "W1", form, "adjudication_required", gl.split_index(SPLITS))


def test_snippet_longer_than_limit_is_rejected(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    form = {**COMPLETE_FORM, "evidence_snippet": "x" * (gl.MAX_SNIPPET_CHARS + 1)}
    with pytest.raises(ValueError, match=f"longer than {gl.MAX_SNIPPET_CHARS}"):
        gl.save_decision(path, "W1", form, "complete", gl.split_index(SPLITS))


def test_save_writes_only_the_chosen_row(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    before = _raw_records(path)
    gl.save_decision(path, "W2", COMPLETE_FORM, "complete", gl.split_index(SPLITS))
    after = _raw_records(path)
    changed = [i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b]
    assert len(changed) == 1 and after[changed[0]].startswith("W2,")
    row = gl.read_rows(path)[1]
    assert row["domain_tags"] == "occurrence_and_monitoring|wastewater_and_treatment"
    assert row["decision_status"] == "complete"
    assert row["abstract"] == ""


def test_queue_puts_dev_and_test_before_train(tmp_path: Path) -> None:
    rows = gl.read_rows(_sheet(tmp_path))
    unlabelled = [row["work_id"] for row in gl.queue(rows, "Unlabelled (dev+test first)")]
    assert unlabelled == ["W2", "W3", "W4", "W1", "W5"]
    assert [row["work_id"] for row in gl.queue(rows, "Unlabelled (all)")] == [
        "W1",
        "W2",
        "W3",
        "W4",
        "W5",
    ]
    assert [row["work_id"] for row in gl.queue(rows, "All")][:3] == ["W2", "W3", "W4"]


def test_queue_views_and_progress(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    gl.save_decision(path, "W2", COMPLETE_FORM, "complete", gl.split_index(SPLITS))
    gl.save_decision(
        path,
        "W3",
        {**COMPLETE_FORM, "evidence_snippet": "x"},
        "adjudication_required",
        gl.split_index(SPLITS),
    )
    rows = gl.read_rows(path)
    assert [r["work_id"] for r in gl.queue(rows, "Needs adjudication")] == ["W3"]
    assert "W2" not in [r["work_id"] for r in gl.queue(rows, "Unlabelled (dev+test first)")]
    assert "W3" not in [r["work_id"] for r in gl.queue(rows, "Unlabelled (all)")]
    assert gl.progress(rows) == {"test": (0, 2), "dev": (1, 1), "train": (0, 2)}
    with pytest.raises(ValueError, match="unknown view"):
        gl.queue(rows, "Nope")


def test_position_after_save_skip_and_search() -> None:
    before = ["W2", "W3", "W4"]
    assert gl.position_after(before, ["W3", "W4"], "W2", 0) == 0  # removed: next slides in
    assert gl.position_after(before, before, "W2", 0) == 1  # skip or adjudication hold
    assert gl.position_after(before, before, "W9", 2) == 2  # searched outside the queue


def test_work_id_search() -> None:
    rows = [{"work_id": "W1234", "split": "dev"}]
    assert gl.normalize_work_id(" 1234 ") == "W1234"
    assert gl.normalize_work_id("w1234") == "W1234"
    assert gl.find_work(rows, "1234") == {"work_id": "W1234", "split": "dev"}
    assert gl.find_work(rows, "") is None
    assert gl.find_work(rows, "W9") is None


def test_header_mismatch_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text("work_id,split\nW1,dev\n", encoding="utf-8")
    with pytest.raises(ValueError, match="header mismatch"):
        gl.read_rows(path)


def test_validate_row_agrees_with_import_annotations(tmp_path: Path) -> None:
    one = SPLITS[:1]  # a one-row sheet, so the importer sees no blank rows
    good = gl.values_from_form(COMPLETE_FORM, "complete")
    bad = gl.values_from_form({**COMPLETE_FORM, "study_type": ""}, "complete")
    for name, values in {"good": good, "bad": bad}.items():
        path = tmp_path / name / "annotations_SC.csv"
        gl.ensure_sheet(path, one, WORKS)
        base = gl.read_rows(path)[0]
        validator_ok, importer_ok = True, True
        try:
            gl.validate_row({**base, **values}, gl.split_index(one))
        except ValueError:
            validator_ok = False
        gl.update_row(path, "W1", values)
        try:
            import_annotations([path], one, guide_version="guide_v2")
        except ValueError:
            importer_ok = False
        assert validator_ok == importer_ok, name
        assert validator_ok is (name == "good")


def _complete_all(path: Path) -> None:
    """Fill every row of the five-work sheet so the importer accepts the whole file."""
    splits = gl.split_index(SPLITS)
    gl.save_decision(path, "W1", COMPLETE_FORM, "complete", splits)
    gl.save_decision(path, "W2", COMPLETE_FORM, "complete", splits)
    gl.save_decision(
        path,
        "W3",
        {**COMPLETE_FORM, "plastic_related": "false", "plastic_tier": None, "domain_tags": []},
        "complete",
        splits,
    )
    gl.save_decision(path, "W4", COMPLETE_FORM, "adjudication_required", splits)
    gl.save_decision(path, "W5", COMPLETE_FORM, "complete", splits)


def test_round_trip_through_import_annotations(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    _complete_all(path)
    imported = import_annotations([path], SPLITS, guide_version="guide_v2", include_test=True)
    by_id = {row["work_id"]: row for row in imported}
    assert set(by_id) == {"W1", "W2", "W3", "W4", "W5"}
    assert by_id["W1"]["decision_status"] == "complete"
    assert by_id["W1"]["domain_tags"] == [
        "occurrence_and_monitoring",
        "wastewater_and_treatment",
    ]
    assert by_id["W3"]["plastic_related"] == "false"
    assert by_id["W4"]["decision_status"] == "adjudication_required"


def test_import_with_full_abstract_metadata_needs_blank_abstract_map(tmp_path: Path) -> None:
    """The sheet keeps abstracts blank, so the importer's metadata check needs the same map."""
    path = _sheet(tmp_path)
    _complete_all(path)
    blank = {k: {**v, "abstract": ""} for k, v in WORKS.items()}
    imported = import_annotations(
        [path], SPLITS, guide_version="guide_v2", works_by_id=blank, include_test=True
    )
    assert len(imported) == 5
    with pytest.raises(ValueError, match="source metadata conflict"):
        import_annotations(
            [path], SPLITS, guide_version="guide_v2", works_by_id=WORKS, include_test=True
        )


def test_choice_lists_match_the_importer_sets() -> None:
    assert set(gl.TIER_OPTIONS) == _TIERS
    assert set(gl.SAMPLING_OPTIONS) == _SAMPLING
    assert set(gl.SOURCE_OPTIONS) == _SOURCES
    assert set(gl.FORM_FIELDS) <= set(ANNOTATION_FIELDS)


def test_study_types_match_guide_v2_and_taxonomy() -> None:
    taxonomy = yaml.safe_load((ROOT / "config" / "taxonomy.yml").read_text(encoding="utf-8"))
    values = taxonomy["add_on_a2"]["study_type"]["values"]
    assert list(gl.STUDY_TYPES) == [v for v in values if v != "unclear_other"]
    guide = (ROOT / "docs" / "LABELING_GUIDE_A2_ADDENDUM.md").read_text(encoding="utf-8")
    for value in gl.STUDY_TYPES:
        assert re.search(rf"^\| {value} \|", guide, re.MULTILINE), value
    # BQ-S5 D1 (approved 2026-11-25): the 8-tag pin is replaced by the one taxonomy list.
    assert list(DOMAIN_TAGS) == [entry["id"] for entry in taxonomy["domain_tags"]]


def test_line_endings_are_kept_for_crlf_and_lf_sheets(tmp_path: Path) -> None:
    path = _sheet(tmp_path)  # csv writes CRLF by default
    assert b"\r\n" in path.read_bytes()
    gl.update_row(path, "W2", {"plastic_related": "true"})
    crlf = path.read_bytes()
    assert crlf.count(b"\n") == crlf.count(b"\r\n")
    path.write_bytes(crlf.replace(b"\r\n", b"\n"))
    gl.update_row(path, "W3", {"plastic_related": "false"})
    assert b"\r" not in path.read_bytes()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        assert len(list(csv.DictReader(stream))) == 5


def test_negative_work_needs_no_other_labels(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    form = {"plastic_related": "false"}
    values = gl.save_decision(path, "W1", form, "complete", gl.split_index(SPLITS))
    assert values["ca_sampled"] == values["study_type"] == values["domain_tags"] == ""
    # Labels left over from an earlier "true" answer are cleared, not saved.
    full = {**COMPLETE_FORM, "plastic_related": "false"}
    assert gl.values_from_form(full, "complete")["study_type"] == ""
    assert gl.values_from_form(full, "complete")["ca_sampled"] == ""


def test_positive_work_still_needs_ca_sampled(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    form = {**COMPLETE_FORM, "ca_sampled": None}
    with pytest.raises(ValueError, match="invalid ca_sampled for W1"):
        gl.save_decision(path, "W1", form, "complete", gl.split_index(SPLITS))


def test_new_design_label_is_saved_and_offered_again(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    form = {**COMPLETE_FORM, "study_type": " Archival specimen-analysis "}
    gl.save_decision(path, "W1", form, "complete", gl.split_index(SPLITS))
    assert gl.read_rows(path)[0]["study_type"] == "archival_specimen_analysis"
    options = gl.study_type_options(gl.read_rows(path))
    assert options[: len(gl.STUDY_TYPES)] == list(gl.STUDY_TYPES)
    assert options[-1] == "archival_specimen_analysis"


def test_paper_link_and_author_line() -> None:
    assert gl.paper_link({"doi": "https://doi.org/10.1/X"}, "W1") == "https://doi.org/10.1/X"
    assert gl.paper_link({"doi": "doi:10.1/x"}, "W1") == "https://doi.org/10.1/x"
    assert gl.paper_link({}, "W9") == "https://openalex.org/W9"
    assert gl.author_line(["A", "B"]) == "A, B"
    many = gl.author_line([f"N{i}" for i in range(12)], limit=4)
    assert many == "N0, N1, N2, ... (12 authors), N11"


def test_load_works_adds_doi_journal_and_authors(tmp_path: Path) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    works = tmp_path / "works.parquet"
    pq.write_table(
        pa.table(
            {
                "work_id": ["W1"],
                "doi": ["https://doi.org/10.1/a"],
                "title": ["T"],
                "abstract": ["A"],
                "year": [2020],
                "journal": ["J"],
            }
        ),
        works,
    )
    pq.write_table(
        pa.table({"work_id": ["W1", "W1"], "author_name": ["First", "Second"]}),
        tmp_path / "authorships.parquet",
    )
    out = gl.load_works(works, ["W1"], fallbacks=())
    assert out["W1"]["authors"] == ["First", "Second"]
    assert out["W1"]["journal"] == "J"
    assert out["W1"]["doi"] == "https://doi.org/10.1/a"


def test_snippet_without_source_gets_one_automatically(tmp_path: Path) -> None:
    path = _sheet(tmp_path)
    title = gl.read_rows(path)[0]["title"]
    splits = gl.split_index(SPLITS)
    form = {**COMPLETE_FORM, "evidence_snippet": "samples were collected", "evidence_source": ""}
    assert gl.save_decision(path, "W1", form, "complete", splits)["evidence_source"] == "abstract"
    form["evidence_snippet"] = f"  {title.upper()} "
    assert gl.save_decision(path, "W1", form, "complete", splits)["evidence_source"] == "title"
    form.update(evidence_snippet="", evidence_source="abstract")
    assert gl.save_decision(path, "W1", form, "complete", splits)["evidence_source"] == ""


def _eval_rows() -> list[dict[str, str]]:
    def row(work_id: str, split: str, role: str, status: str = "") -> dict[str, str]:
        return {
            "work_id": work_id,
            "split": split,
            "sample_role": role,
            "decision_status": status,
        }

    return [
        row("W10", "train", "pool"),
        row("W11", "dev", "leak_test"),
        row("W12", "dev", "pool"),
        row("W13", "dev", "pool", "complete"),
        row("W14", "test", "pool"),
        row("W15", "test", "pool", "adjudication_required"),
        row("W16", "test", "pool", "complete"),
        row("W17", "test", "leak_test"),
    ]


def test_in_eval_set_is_dev_and_test_pool_only() -> None:
    flags = {r["work_id"]: gl.in_eval_set(r) for r in _eval_rows()}
    assert [w for w, ok in flags.items() if ok] == ["W12", "W13", "W14", "W15", "W16"]


def test_eval_views_include_only_eval_set_and_order_test_first() -> None:
    rows = _eval_rows()
    assert gl.VIEWS[:2] == ("Evaluation set: unlabelled", "Evaluation set: all")
    unlabelled = [r["work_id"] for r in gl.queue(rows, "Evaluation set: unlabelled")]
    assert unlabelled == ["W14", "W12"]  # test before dev; complete and holds excluded
    everything = [r["work_id"] for r in gl.queue(rows, "Evaluation set: all")]
    assert everything == ["W14", "W15", "W16", "W12", "W13"]


def test_eval_progress_counts_complete_over_eval_set() -> None:
    assert gl.eval_progress(_eval_rows()) == (2, 5)
    assert gl.eval_progress([]) == (0, 0)


def test_load_prior_relevance_rules(tmp_path: Path) -> None:
    overrides = tmp_path / "overrides_works.csv"
    fields = ["work_id", "field", "value", "reason", "reviewed_by", "reviewed_at"]
    rows = [
        {
            "work_id": "W1",
            "field": "plastic_related",
            "value": "true",
            "reason": "x",
            "reviewed_by": "SC",
            "reviewed_at": "2026-01-02",
        },
        {
            "work_id": "W2",
            "field": "exclude",
            "value": "true",
            "reason": "not_relevant: x",
            "reviewed_by": "SC",
            "reviewed_at": "2026-01-03",
        },
        {
            "work_id": "W3",
            "field": "exclude",
            "value": "true",
            "reason": "duplicate",
            "reviewed_by": "SC",
            "reviewed_at": "2026-01-04",
        },
        {
            "work_id": "W4",
            "field": "plastic_related",
            "value": "true",
            "reason": "x",
            "reviewed_by": "SC",
            "reviewed_at": "2026-01-05",
        },
        {
            "work_id": "W5",
            "field": "plastic_related",
            "value": "false",
            "reason": "x",
            "reviewed_by": "SC",
            "reviewed_at": "2026-01-06",
        },
    ]
    with overrides.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    relevance = tmp_path / "work_relevance.csv"
    with relevance.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["work_id", "owner_review"])
        writer.writeheader()
        writer.writerows(
            [
                {"work_id": "W1", "owner_review": "confirmed"},
                {"work_id": "W2", "owner_review": "pending"},
                {"work_id": "W4", "owner_review": "changed"},
            ]
        )
    prior = gl.load_prior_relevance(overrides, relevance)
    assert prior == {
        "W2": {"value": "false", "date": "2026-01-03", "source": "AT-1 audit"},
    }
    assert gl.load_prior_relevance(overrides, tmp_path / "absent.csv") == {
        "W1": {"value": "true", "date": "2026-01-02", "source": "AT-1 audit"},
        "W2": {"value": "false", "date": "2026-01-03", "source": "AT-1 audit"},
        "W4": {"value": "true", "date": "2026-01-05", "source": "AT-1 audit"},
    }


def test_load_prior_relevance_missing_files_gives_empty(tmp_path: Path) -> None:
    assert gl.load_prior_relevance(tmp_path / "a.csv", tmp_path / "b.csv") == {}


def test_load_works_keeps_a_blanked_abstract_blank(tmp_path: Path) -> None:
    """Normalization blanks mis-attached abstracts; the raw fallback must not restore them."""
    import json

    import pyarrow as pa
    import pyarrow.parquet as pq

    works = tmp_path / "works.parquet"
    pq.write_table(
        pa.table({"work_id": ["W1"], "title": ["Nematodes"], "abstract": [""], "year": [1998]}),
        works,
    )
    teaser = "Micro-nano plastics originating from the prevalent usage of plastics " * 3
    raw_rows = []
    for i, title in enumerate(["Nematodes", "Galaxies", "Enzymes", "Volcanoes"], start=1):
        work = {
            "title": title,
            "publication_year": 1998,
            "doi": f"https://doi.org/10.1073/pnas.{i}",
            "abstract_inverted_index": {f"{w}{n}": [n] for n, w in enumerate(teaser.split())},
            "primary_location": {"source": {"display_name": "PNAS"}},
        }
        raw_rows.append({"openalex_id": f"https://openalex.org/W{i}", "raw_json": json.dumps(work)})
    raw = tmp_path / "raw.parquet"
    pq.write_table(pa.Table.from_pylist(raw_rows), raw)
    out = gl.load_works(works, ["W1", "W2"], fallbacks=(raw,), authorships=tmp_path / "none")
    assert not out["W1"]["abstract"]  # normalized blank wins
    assert out["W1"]["journal"] == "PNAS"  # display fields still filled
    assert not out["W2"]["abstract"]  # fallback-only work: same QC blanks it


# --- BQ-S5 (approved 2026-11-25, H40): lifecycle tier, centrality, lens, origin ----------


def test_bq_s5_option_lists_match_importer_and_taxonomy() -> None:
    taxonomy = yaml.safe_load((ROOT / "config" / "taxonomy.yml").read_text(encoding="utf-8"))
    facets = taxonomy["facets"]
    assert set(gl.TIER_OPTIONS) == _TIERS == set(taxonomy["tiers"])
    assert set(gl.LENS_OPTIONS) == LENS_VALUES == set(facets["analytic_lens"]["values"])
    centrality = set(facets["plastics_centrality"]["values"])
    assert set(gl.CENTRALITY_OPTIONS) == PLASTICS_CENTRALITY_VALUES == centrality
    assert set(gl.ORIGIN_OPTIONS) == ORIGIN_VALUES == set(facets["origin"]["values"])
    assert set(gl.LENS_HELP) == set(gl.LENS_OPTIONS)
    assert set(gl.CENTRALITY_HELP) == set(gl.CENTRALITY_OPTIONS)
    assert set(gl.ORIGIN_HELP) == set(gl.ORIGIN_OPTIONS)


def test_domain_tag_choices_are_the_one_taxonomy_list_with_experimental_marked() -> None:
    taxonomy = yaml.safe_load((ROOT / "config" / "taxonomy.yml").read_text(encoding="utf-8"))
    assert list(DOMAIN_TAGS) == [entry["id"] for entry in taxonomy["domain_tags"]]
    experimental = {entry["id"] for entry in taxonomy["domain_tags"] if entry.get("experimental")}
    assert experimental == set(EXPERIMENTAL_DOMAIN_TAGS)
    assert gl.tag_label("culture_media_and_discourse") == (
        "culture_media_and_discourse (experimental)"
    )
    assert gl.tag_label("air") == "air"


def test_lens_without_evidence_is_refused_and_nothing_is_written(tmp_path: Path) -> None:
    form = {**COMPLETE_FORM, "analytic_lens": ["waste_colonialism"], "lens_evidence": "  "}
    with pytest.raises(ValueError, match="needs a quoted excerpt"):
        gl.values_from_form(form, "complete")
    path = _sheet(tmp_path)
    before = _raw_records(path)
    with pytest.raises(ValueError, match="needs a quoted excerpt"):
        gl.save_decision(path, "W1", form, "complete", gl.split_index(SPLITS))
    assert _raw_records(path) == before


def test_lens_with_evidence_is_saved_sorted(tmp_path: Path) -> None:
    form = {
        **COMPLETE_FORM,
        "plastic_tier": "lifecycle_and_society",
        "domain_tags": ["policy_law_and_governance"],
        "analytic_lens": ["responsibility_shifting", "waste_colonialism"],
        "lens_evidence": "waste colonialism names the export of plastic waste",
    }
    path = _sheet(tmp_path)
    values = gl.save_decision(path, "W2", form, "complete", gl.split_index(SPLITS))
    assert values["analytic_lens"] == "responsibility_shifting|waste_colonialism"
    row = gl.read_rows(path)[1]
    assert row["lens_evidence"] == "waste colonialism names the export of plastic waste"
    assert row["analytic_lens"] == "responsibility_shifting|waste_colonialism"


def test_centrality_is_kept_only_for_the_lifecycle_tier(tmp_path: Path) -> None:
    lifecycle = {
        **COMPLETE_FORM,
        "plastic_tier": "lifecycle_and_society",
        "domain_tags": ["lca_and_sustainability"],
        "plastics_centrality": "substantial",
        "origin": "secondary",
    }
    values = gl.values_from_form(lifecycle, "complete")
    assert values["plastics_centrality"] == "substantial"
    assert values["origin"] == "secondary"
    # A centrality value sent with another tier is dropped, not saved.
    core = gl.values_from_form({**COMPLETE_FORM, "plastics_centrality": "primary"}, "complete")
    assert core["plastics_centrality"] == "not_assessed"
    # A lifecycle work with no centrality chosen gets the D7 default.
    blank = gl.values_from_form({**lifecycle, "plastics_centrality": None}, "complete")
    assert blank["plastics_centrality"] == "not_assessed"
    path = _sheet(tmp_path)
    gl.save_decision(path, "W1", lifecycle, "complete", gl.split_index(SPLITS))
    assert gl.read_rows(path)[0]["plastics_centrality"] == "substantial"


def test_validator_rejects_centrality_on_a_non_lifecycle_row(tmp_path: Path) -> None:
    row = {
        **gl.read_rows(_sheet(tmp_path))[0],
        **gl.values_from_form(COMPLETE_FORM, "complete"),
        "plastics_centrality": "primary",
    }
    with pytest.raises(ValueError, match="only for lifecycle_and_society"):
        gl.validate_row(row, gl.split_index(SPLITS))


def test_hold_and_negative_work_clear_the_bq_s5_facets() -> None:
    form = {
        **COMPLETE_FORM,
        "plastic_tier": "lifecycle_and_society",
        "plastics_centrality": "primary",
        "analytic_lens": ["waste_colonialism"],
        "lens_evidence": "x",
        "origin": "primary",
    }
    hold = gl.values_from_form(form, "adjudication_required")
    assert hold["analytic_lens"] == hold["lens_evidence"] == hold["origin"] == ""
    assert hold["plastics_centrality"] == "not_assessed"
    negative = gl.values_from_form({**form, "plastic_related": "false"}, "complete")
    assert negative["analytic_lens"] == negative["lens_evidence"] == negative["origin"] == ""
    assert negative["plastics_centrality"] == "not_assessed"


def test_legacy_sheet_rows_are_widened_and_keep_their_cells(tmp_path: Path) -> None:
    path = tmp_path / "annotations" / "annotations_SC.csv"
    assert gl.ensure_sheet(path, SPLITS[:3], WORKS) is True
    # Rewrite the three rows with the pre-BQ-S5 header and CRLF line endings.
    crlf = chr(13) + chr(10)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        table = list(csv.reader(stream))
    width = len(LEGACY_ANNOTATION_FIELDS)
    keep = [ANNOTATION_FIELDS.index(f) for f in LEGACY_ANNOTATION_FIELDS]
    legacy = [[line[i] for i in keep] for line in table]
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        csv.writer(stream, lineterminator=crlf).writerows(legacy)
    before = _raw_records(path)
    read = gl.read_rows(path)
    assert read[0]["analytic_lens"] == ""  # old rows read as blank
    # Each legacy cell is read by its own header, not shifted into the BQ-S5 columns.
    for line, row in zip(legacy[1:], read, strict=True):
        assert [row[f] for f in LEGACY_ANNOTATION_FIELDS] == line

    gl.save_decision(path, "W2", COMPLETE_FORM, "complete", gl.split_index(SPLITS[:3]))

    with path.open(encoding="utf-8-sig", newline="") as stream:
        after = list(csv.reader(stream))
    assert after[0] == list(ANNOTATION_FIELDS)
    assert all(len(line) == len(ANNOTATION_FIELDS) for line in after)
    added = [f for f in ANNOTATION_FIELDS if f not in LEGACY_ANNOTATION_FIELDS]
    for old_line, new_line in zip(legacy[1:], after[1:], strict=True):
        if new_line[0] == "W2":
            continue
        moved = dict(zip(ANNOTATION_FIELDS, new_line, strict=True))
        assert [moved[f] for f in LEGACY_ANNOTATION_FIELDS] == old_line
        assert {moved[f] for f in added} == {""}
    raw = path.read_bytes()
    assert raw.startswith(bytes([0xEF, 0xBB, 0xBF]))
    after_raw = _raw_records(path)
    assert all(line.endswith(crlf) for line in after_raw)
    assert len(before) == len(after_raw) and width < len(ANNOTATION_FIELDS)
    assert gl.read_rows(path)[1]["domain_tags"] == (
        "occurrence_and_monitoring|wastewater_and_treatment"
    )


# --- global adaptive block (BQ-G4) -------------------------------------------------------


def _global_draws() -> list[dict[str, str]]:
    return [
        {"round": "0", "stratum": "s|a|low", "work_id": "W1"},
        {"round": "0", "stratum": "s|a|low", "work_id": "W2"},
        {"round": "1", "stratum": "t|b|high", "work_id": "W3"},
    ]


def test_global_sheet_is_created_then_only_appended(tmp_path):
    sheet = tmp_path / "annotations_global_SC.csv"
    assert gl.sync_global_sheet(sheet, _global_draws()) == 3
    first = sheet.read_bytes()
    assert first.decode("utf-8").splitlines()[0] == ",".join(gl.GLOBAL_FIELDS)
    assert all(row["title"] == "" and row["abstract"] == "" for row in gl.read_rows(sheet))
    assert gl.sync_global_sheet(sheet, _global_draws()) == 0  # nothing new: no rewrite
    more = [*_global_draws(), {"round": "2", "stratum": "t|b|high", "work_id": "W4"}]
    assert gl.sync_global_sheet(sheet, more) == 1
    assert sheet.read_bytes().startswith(first)


def test_global_save_uses_guide_v3_and_leaves_other_rows_alone(tmp_path):
    sheet = tmp_path / "annotations_global_SC.csv"
    gl.sync_global_sheet(sheet, _global_draws())
    before = sheet.read_bytes()
    index = gl.global_split_index(_global_draws())
    form = {"plastic_related": "false"}
    with pytest.raises(ValueError):
        gl.save_decision(sheet, "W1", form, "complete", index)  # default guide_v2 is refused
    assert sheet.read_bytes() == before
    gl.save_decision(sheet, "W1", form, "complete", index, guide_version=gl.GLOBAL_GUIDE_VERSION)
    rows = {row["work_id"]: row for row in gl.read_rows(sheet)}
    assert rows["W1"]["decision_status"] == "complete"
    assert rows["W1"]["round"] == "0" and rows["W1"]["stratum"] == "s|a|low"
    assert rows["W2"]["decision_status"] == ""
    after = sheet.read_text(encoding="utf-8").splitlines()
    assert after[2] == before.decode("utf-8").splitlines()[2]  # W2 row bytes unchanged


def test_global_views_queue_and_progress(tmp_path):
    sheet = tmp_path / "annotations_global_SC.csv"
    gl.sync_global_sheet(sheet, _global_draws())
    index = gl.global_split_index(_global_draws())
    gl.save_decision(
        sheet,
        "W1",
        {"plastic_related": "false"},
        "complete",
        index,
        guide_version=gl.GLOBAL_GUIDE_VERSION,
    )
    rows = gl.read_rows(sheet)
    assert gl.global_round_views(rows) == [
        "Unlabelled (all rounds)",
        "All",
        "Needs adjudication",
        "Round 0: unlabelled",
        "Round 0: all",
        "Round 1: unlabelled",
        "Round 1: all",
    ]
    assert [r["work_id"] for r in gl.global_queue(rows, "Round 0: unlabelled")] == ["W2"]
    assert [r["work_id"] for r in gl.global_queue(rows, "Round 0: all")] == ["W1", "W2"]
    assert [r["work_id"] for r in gl.global_queue(rows, "Unlabelled (all rounds)")] == ["W2", "W3"]
    assert gl.global_progress(rows) == {"s|a|low": (1, 2), "t|b|high": (0, 1)}
    with pytest.raises(ValueError):
        gl.global_queue(rows, "Evaluation set: all")


def test_global_sheet_rejects_a_ca_sheet(tmp_path):
    ca = tmp_path / "annotations_SC.csv"
    ca.write_text(",".join(gl.ANNOTATION_FIELDS) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        gl.sync_global_sheet(ca, _global_draws())


def test_load_global_abstracts_reads_local_pages_only(tmp_path):
    import gzip
    import json

    pages = tmp_path / "pages"
    pages.mkdir()
    record = {
        "id": "https://openalex.org/W9",
        "abstract_inverted_index": {"plastic": [0], "waste": [1]},
    }
    with gzip.open(pages / "1950_00001.jsonl.gz", "wt", encoding="utf-8") as handle:
        handle.write('{"header": true}\n')
        handle.write(json.dumps(record) + "\n")
    found = gl.load_global_abstracts(pages, {"W9", "W404"})
    assert found == {"W9": "plastic waste"}
    assert sorted(p.name for p in tmp_path.rglob("*")) == ["1950_00001.jsonl.gz", "pages"]


def test_global_app_smoke_labels_one_work(tmp_path, monkeypatch):
    """Streamlit AppTest on a tiny fixture: one work per screen, one click saves, no score shown."""
    import gzip
    import json
    import sys

    import pyarrow as pa
    import pyarrow.parquet as pq

    st = pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    app = Path(__file__).resolve().parent.parent / "scripts" / "review_gold_labels_app.py"
    works = tmp_path / "works.parquet"
    pq.write_table(
        pa.Table.from_pylist(
            [
                {
                    "work_id": "W1",
                    "title": "Microplastic debris in rivers",
                    "publication_year": 2020,
                },
                {"work_id": "W2", "title": "Plastic bag policy review", "publication_year": 2021},
            ]
        ),
        works,
    )
    pages = tmp_path / "pages"
    pages.mkdir()
    with gzip.open(pages / "p_00001.jsonl.gz", "wt", encoding="utf-8") as handle:
        handle.write("{}\n")
        for work_id, words in (("W1", ["microplastic", "rivers"]), ("W2", ["bag", "policy"])):
            index = {word: [i] for i, word in enumerate(words)}
            handle.write(
                json.dumps(
                    {"id": f"https://openalex.org/{work_id}", "abstract_inverted_index": index}
                )
                + "\n"
            )
    ledger = tmp_path / "draws.csv"
    ledger.write_text("round,stratum,work_id\n0,s|a|low,W1\n0,s|a|low,W2\n", encoding="utf-8")
    sheet = tmp_path / "annotations_global_SC.csv"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            str(app),
            "--global",
            "--ledger",
            str(ledger),
            "--works",
            str(works),
            "--pages",
            str(pages),
            "--sheet",
            str(sheet),
        ],
    )
    st.cache_resource.clear()
    at = AppTest.from_file(str(app), default_timeout=120).run()
    assert not at.exception
    import re

    markup = " ".join(str(element.value) for element in at.get("html"))
    shown = re.sub(r"<[^>]+>", "", markup)  # highlight marks split words; compare the text
    assert "Microplastic debris in rivers" in shown
    assert "microplastic rivers" in shown.lower()
    assert "s|a|low" not in shown and "low" not in " ".join(c.value for c in at.caption)
    at.radio(key="W1|plastic_related").set_value("false")
    save = next(button for button in at.button if button.label == "Save and next")
    save.click().run()
    assert not at.exception
    rows = {row["work_id"]: row for row in gl.read_rows(sheet)}
    assert rows["W1"]["decision_status"] == "complete"
    assert rows["W1"]["plastic_related"] == "false"
    assert rows["W2"]["decision_status"] == ""
    st.cache_resource.clear()
