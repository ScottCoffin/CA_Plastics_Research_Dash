"""GP-5: California-schema institution payloads for a registry region (synthetic inputs only)."""

from __future__ import annotations

import gzip
import importlib.util
import json
import random
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.build import region_export as rx
from atlas.build.export_site import SCHEMA_VERSION as CA_SCHEMA_VERSION
from atlas.build.region_pages import SCREENING_STATUS

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "build_region_export.py"
CA_KEYS = json.loads(
    (REPO_ROOT / "tests" / "fixtures" / "region_export" / "california_keys.json").read_text(
        encoding="utf-8"
    )
)


def _script():
    spec = importlib.util.spec_from_file_location("build_region_export", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _work(work_id, year, title, topic="Plastic waste", cited=3):
    return {
        "work_id": work_id,
        "title": title,
        "publication_year": year,
        "publication_date": f"{year}-06-01",
        "type": "article",
        "primary_topic_name": topic,
        "cited_by_count": cited,
        "doi": f"https://doi.org/10.1/{work_id}",
    }


def _auth(work_id, pos, author_id, name, inst, country="NO", author_countries=()):
    return {
        "work_id": work_id,
        "author_position": pos,
        "author_id": author_id,
        "author_name": name,
        "author_orcid": None,
        "institution_id": inst,
        "institution_country": country,
        "author_countries": list(author_countries),
    }


def _inst(inst_id, name, country, typ):
    return {
        "institution_id": inst_id,
        "display_name": name,
        "ror": f"https://ror.org/{inst_id.lower()}",
        "country_code": country,
        "type": typ,
    }


def _region_inputs() -> rx.RegionInputs:
    works = [
        _work("W1", 2020, "B paper", topic="Microplastics"),
        _work("W2", 2021, "A paper", topic="Recycling"),
        _work("W3", 2021, "Belgian only"),  # country BE only
        _work("W4", 2022, "Registry only"),  # registry_region row, no country row
        _work("W5", 2022, "Foreign institution only"),  # NO country, no NO institution
    ]
    work_regions = [
        {
            "work_id": "W1",
            "region_kind": "country",
            "region_code": "NO",
            "basis": "institution_country",
        },
        {
            "work_id": "W2",
            "region_kind": "country",
            "region_code": "NO",
            "basis": "institution_country",
        },
        {
            "work_id": "W3",
            "region_kind": "country",
            "region_code": "BE",
            "basis": "institution_country",
        },
        {
            "work_id": "W4",
            "region_kind": "registry_region",
            "region_code": "norway",
            "basis": "registry_institution",
        },
        {
            "work_id": "W5",
            "region_kind": "country",
            "region_code": "NO",
            "basis": "institution_country",
        },
    ]
    authorships = [
        _auth("W1", 1, "A1", "Ada One", "I1"),
        _auth("W1", 2, "A2", "Bo Two", "I1"),
        _auth("W1", 3, "A3", "Cy Three", "I4", "BE"),
        _auth("W2", 1, "A1", "Ada One", "I1"),
        _auth("W2", 2, "A4", "Di Four", "I2"),
        _auth("W3", 1, "A6", "Ed Six", "I4", "BE"),
        _auth("W5", 1, "A5", "Fy Five", "I4", "BE"),
    ]
    institutions = [
        _inst("I1", "Norwegian Uni", "NO", "education"),
        _inst("I2", "Norwegian Co", "NO", "company"),
        _inst("I3", "Unused Norwegian Body", "NO", "nonprofit"),  # on no region work
        _inst("I4", "Belgian Uni", "BE", "education"),  # other country
    ]
    return rx.RegionInputs(works, work_regions, authorships, institutions)


def _export(
    inputs: rx.RegionInputs | None = None, *, metrics_path: Path | None = None
) -> rx.RegionExport:
    return rx.build_region_export(
        "norway",
        "NO",
        inputs or _region_inputs(),
        "2026-11-26T00:00:00+00:00",
        **({"metrics_path": metrics_path} if metrics_path is not None else {}),
    )


def test_region_rising_scores_use_region_work_citations_and_threshold(monkeypatch):
    class FixedDateTime:
        @staticmethod
        def now(tz):
            return datetime(2026, 7, 1, tzinfo=tz)

    monkeypatch.setattr(rx, "datetime", FixedDateTime)
    years = range(2021, 2026)
    citation_series = {
        "A1": [0, 1, 2, 3, 4],
        "A2": [4, 3, 2, 1, 0],
        "A3": [1, 0, 0, 0, 0],
    }
    works_by_id = {}
    rows_by_work = {}
    raw = {}
    names = {}
    for author_id, counts in citation_series.items():
        names[author_id] = author_id
        for index, (year, count) in enumerate(zip(years, counts, strict=True)):
            work_id = f"{author_id}-W{index}"
            works_by_id[work_id] = _work(work_id, year, work_id)
            rows_by_work[work_id] = [_auth(work_id, 1, author_id, author_id, "I1")]
            raw[work_id] = rx.RawWorkFields(cited_by_year=((year, count),))
        # The export's minimum is two works per author.
        second_id = f"{author_id}-W5"
        works_by_id[second_id] = _work(second_id, 2025, second_id)
        rows_by_work[second_id] = [_auth(second_id, 1, author_id, author_id, "I1")]
        raw[second_id] = rx.RawWorkFields(cited_by_year=((2025, 0),))

    authors = rx._index_authors(
        list(works_by_id),
        "NO",
        works_by_id,
        names,
        rows_by_work,
        raw=raw,
    )
    by_id = {author["author_id"]: author for author in authors}
    # Five-year field shares yield slopes of +25 and -21 percentage points/year.
    assert by_id["A1"]["rising_score"] == 25.0
    assert by_id["A1"]["rising_pct"] == 100
    assert by_id["A2"]["rising_score"] == -21.0
    assert by_id["A2"]["rising_pct"] == 0
    assert by_id["A3"]["rising_score"] is None
    assert by_id["A3"]["rising_pct"] is None


def test_region_rising_stays_null_without_yearly_citation_data(monkeypatch):
    class FixedDateTime:
        @staticmethod
        def now(tz):
            return datetime(2026, 7, 1, tzinfo=tz)

    monkeypatch.setattr(rx, "datetime", FixedDateTime)
    works = {f"W{i}": _work(f"W{i}", 2024, f"Work {i}") for i in (1, 2)}
    authors = rx._index_authors(
        ["W1", "W2"],
        "NO",
        works,
        {"A1": "Author"},
        {
            "W1": [_auth("W1", 1, "A1", "Author", "I1")],
            "W2": [_auth("W2", 1, "A1", "Author", "I1")],
        },
        raw={},
    )
    assert authors[0]["rising_score"] is None
    assert authors[0]["rising_pct"] is None


def test_schema_version_matches_california_builder():
    assert rx.SCHEMA_VERSION == CA_SCHEMA_VERSION


def test_key_sets_match_california_fixture():
    assert set(CA_KEYS["institution"]) == rx.INSTITUTION_KEYS
    assert set(CA_KEYS["top_expert"]) == rx.TOP_EXPERT_KEYS
    assert set(CA_KEYS["institutions_file"]) == rx.INSTITUTIONS_FILE_KEYS
    assert set(CA_KEYS["index_file"]) == rx.INDEX_FILE_KEYS
    assert set(CA_KEYS["index_counts"]) == {
        "authors",
        "ca_institutions",
        "institutions",
        "labeled_works",
        "works",
    }
    assert set(CA_KEYS["index_author"]) == rx.INDEX_AUTHOR_KEYS
    assert set(CA_KEYS["institution_works_file"]) == rx.INSTITUTION_WORKS_FILE_KEYS
    assert set(CA_KEYS["institution_works_institution"]) - {"scope"} == (
        rx.INSTITUTION_WORKS_INSTITUTION_KEYS - {"scope"}
    )
    assert set(CA_KEYS["expert"]) == rx.EXPERT_KEYS
    # Only the screening key is new; every other California key is present.
    assert set(CA_KEYS["index_work"]) | {"screening_status"} == rx.INDEX_WORK_KEYS
    assert set(CA_KEYS["full_work"]) | {"screening_status"} == rx.FULL_WORK_KEYS


def test_region_selection_by_country_code_only():
    export = _export()
    assert [w["work_id"] for w in export.index["works"]] == ["W1", "W2"]


def test_institution_filter_country_and_presence_on_region_work():
    export = _export()
    ids = [row["inst_id"] for row in export.institutions["institutions"]]
    assert ids == ["I1", "I2"]  # I3 has no region work, I4 is Belgian


def test_institution_metrics_and_atlas_type():
    rows = {r["inst_id"]: r for r in _export().institutions["institutions"]}
    i1 = rows["I1"]
    assert i1["work_count"] == 2
    assert i1["author_count"] == 2
    assert i1["years"] == [2020, 2021]
    assert i1["atlas_type"] == "other"  # education maps to other
    assert rows["I2"]["atlas_type"] == "company"
    assert rows["I2"]["work_count"] == 1 and rows["I2"]["author_count"] == 1


def test_top_experts_follow_california_rule_and_shape():
    i1 = {r["inst_id"]: r for r in _export().institutions["institutions"]}["I1"]
    assert [e["author_id"] for e in i1["top_experts"]] == ["A1", "A2"]
    assert i1["top_experts"][0] == {
        "author_id": "A1",
        "in_atlas_index": True,
        "name": "Ada One",
        "topic": "Microplastics",
        "works": 2,
    }


def test_experts_link_only_to_authors_with_an_author_file():
    export = _export()
    assert export.author_files, "fixture should have an author with two or more region works"
    assert set(export.author_files) == {a["author_id"] for a in export.index["authors"]}
    for payload in export.institution_works.values():
        assert payload["experts"], "fixture institutions should have experts"
        for expert in payload["experts"]:
            assert expert["in_atlas_index"] is (expert["author_id"] in export.author_files)


def test_author_files_follow_the_california_layout():
    export = _export()
    for author_id, payload in export.author_files.items():
        assert set(payload) == {"author", "schema_version", "works"}
        assert set(payload["author"]) == rx.AUTHOR_FILE_KEYS
        assert payload["author"]["author_id"] == author_id
        assert payload["author"]["h_index"] is None and payload["author"]["m_quotient"] is None
        assert len(payload["works"]) >= rx.MIN_AUTHOR_WORKS
        for work in payload["works"]:
            assert rx.AUTHOR_FILE_WORK_REQUIRED_KEYS <= set(work) <= rx.AUTHOR_FILE_WORK_KEYS
            assert author_id in [a["id"] for a in work["authors"]]


def test_region_author_metrics_and_work_based_plastics_counts(tmp_path):
    metrics_path = tmp_path / "region_author_metrics.json"
    metrics_path.write_text(
        json.dumps(
            {
                "schema": "region-author-metrics-v1",
                "fetched_at": "2026-11-28",
                "authors": {
                    "A1": {
                        "h_index": 8,
                        "cited_by_count": 91,
                        "fetched_at": "2026-11-28",
                        "first_pub_year": 2000,
                        "career_fetched_at": "2026-11-28",
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    export = _export(metrics_path=metrics_path)
    indexed = {author["author_id"]: author for author in export.index["authors"]}
    assert indexed["A1"]["h_index"] == 8
    assert indexed["A1"]["cited_by_count"] == 91
    assert indexed["A1"]["plastic_works_count"] == 2
    assert indexed["A1"]["plastic_citations"] == 6
    assert indexed["A1"]["first_pub_year"] is None
    assert indexed["A1"]["early_career"] is None
    assert indexed["A1"]["m_quotient"] is None
    assert indexed["A1"]["rising_pct"] is None
    assert indexed["A1"]["rising_score"] is None
    file_author = export.author_files["A1"]["author"]
    assert file_author["h_index"] == 8 and file_author["cited_by_count"] == 91
    assert file_author["plastic_works_count"] == 2 and file_author["plastic_citations"] == 6
    assert file_author["citations_by_year"] == []


def test_region_career_metrics_drive_first_publication_and_early_career(tmp_path):
    metrics_path = tmp_path / "region_author_metrics.json"
    metrics_path.write_text(
        json.dumps(
            {
                "schema": "region-author-metrics-v2",
                "fetched_at": "2026-11-28",
                "authors": {
                    "A1": {
                        "h_index": 8,
                        "cited_by_count": 91,
                        "fetched_at": "2026-11-28",
                        "first_pub_year": 2016,
                        "works_by_year": {"1980": 1, "2016": 2},
                        "career_fetched_at": "2026-11-28",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    export = _export(metrics_path=metrics_path)
    indexed = {author["author_id"]: author for author in export.index["authors"]}
    row = indexed["A1"]
    assert row["first_year"] == 2020
    assert row["first_pub_year"] == 2016
    assert row["early_career"] is True
    assert row["m_quotient"] == rx.expert_metrics.m_quotient(8, 2016, rx.datetime.now(rx.UTC).year)
    assert export.author_files["A1"]["author"]["first_year"] == 2020


def test_region_author_plastic_citations_ignore_null_work_counts(tmp_path):
    inputs = _region_inputs()
    inputs.works[0]["cited_by_count"] = None
    export = _export(inputs)
    indexed = {author["author_id"]: author for author in export.index["authors"]}
    assert indexed["A1"]["plastic_citations"] == 3


def test_missing_metrics_cache_keeps_null_career_values_and_validates(tmp_path):
    metrics_path = tmp_path / "missing.json"
    export = _export(metrics_path=metrics_path)
    indexed = {author["author_id"]: author for author in export.index["authors"]}
    assert indexed["A1"]["h_index"] is None
    assert indexed["A1"]["cited_by_count"] is None
    assert indexed["A1"]["first_year"] == 2020
    assert indexed["A1"]["first_pub_year"] is None
    assert indexed["A1"]["early_career"] is None
    assert indexed["A1"]["m_quotient"] is None
    out = tmp_path / "norway"
    rx.write_export(out, export)
    rx.write_bundle(out, export.index["generated_at"])
    assert rx.validate_structure(out) == []


def test_author_file_key_sets_match_california_fixture():
    assert set(CA_KEYS["author_file_top"]) == rx.AUTHOR_FILE_TOP_KEYS
    assert set(CA_KEYS["author_file_author"]) == rx.AUTHOR_FILE_KEYS
    # Region author-file works carry a subset of California's work keys (GP-SCALE-2 slimming).
    assert rx.AUTHOR_FILE_WORK_KEYS <= set(CA_KEYS["author_file_work"])
    assert rx.AUTHOR_FILE_WORK_REQUIRED_KEYS <= rx.AUTHOR_FILE_WORK_KEYS


def test_author_file_works_omit_null_keys_and_unread_keys():
    export = _export()
    unread = {"author_names", "screening_status", "pub_date", "type", "primary_topic", "license"}
    works = [w for payload in export.author_files.values() for w in payload["works"]]
    assert works
    for work in works:
        assert not unread & set(work)
        for key, value in work.items():
            assert value is not None or key in rx.AUTHOR_FILE_WORK_REQUIRED_KEYS
        assert "ca_led" not in work and "plastic_related" not in work
        assert isinstance(work["author_ids"], list)


def test_validate_structure_accepts_slim_author_rows_and_rejects_unknown_key(tmp_path):
    out = tmp_path / "norway"
    rx.write_export(out, _export())
    assert rx.validate_structure(out) == []
    path = sorted((out / "authors").glob("*.json"))[0]
    payload = json.loads(path.read_text(encoding="utf-8"))
    original = payload["works"][0].copy()
    payload["works"][0]["screening_status"] = "screened"
    path.write_bytes(rx.encode(payload))
    assert any(f"authors/{path.name} work keys" in p for p in rx.validate_structure(out))
    payload["works"][0] = {k: v for k, v in original.items() if k != "title"}
    path.write_bytes(rx.encode(payload))
    assert any(f"authors/{path.name} work keys" in p for p in rx.validate_structure(out))


def test_null_california_only_fields_and_region_values():
    export = _export()
    for row in export.institutions["institutions"]:
        assert row["ca_flag"] is False
        assert row["region"] == "norway"
        assert row["domain_tags"] == []
        assert row["lat"] is None and row["lon"] is None and row["city"] is None
    for work in export.index["works"]:
        assert work["screening_status"] == SCREENING_STATUS
        assert work["plastic_related"] is None
        assert work["ca_led"] is None
    for author in export.index["authors"]:
        assert author["h_index"] is None and author["ca_works_count"] is None
    works_file = export.institution_works["I1"]
    assert works_file["institution"]["scope"] == "region"
    assert "ca_connection" not in works_file["works"][0]


def test_institution_works_and_index_references_are_consistent():
    export = _export()
    index_ids = {w["work_id"] for w in export.index["works"]}
    assert set(export.institution_works) == {"I1", "I2"}
    for inst_id, payload in export.institution_works.items():
        assert payload["schema_version"] == rx.SCHEMA_VERSION
        assert payload["institution"]["inst_id"] == inst_id
        assert {w["work_id"] for w in payload["works"]} <= index_ids
    # Index authors are the authors with an author file (two or more region works).
    assert [a["author_id"] for a in export.index["authors"]] == ["A1"]
    assert export.index["counts"]["works"] == 2
    assert export.index["counts"]["institutions"] == 2


def test_author_index_requires_a_region_authorship_but_keeps_all_region_works():
    works = [_work("W1", 2020, "First"), _work("W2", 2021, "Second")]
    work_regions = [
        {
            "work_id": work["work_id"],
            "region_kind": "country",
            "region_code": "CA",
            "basis": "institution_country",
        }
        for work in works
    ]
    authorships = [
        _auth("W1", 1, "LOCAL", "Local Author", "I-CA", "CA"),
        _auth("W1", 2, "FOREIGN", "Foreign Coauthor", "I-US", "US", ["US"]),
        _auth("W1", 3, "MIXED", "Mixed Author", "I-CA", "CA"),
        _auth("W2", 1, "LOCAL", "Local Author", "I-CA", "CA"),
        _auth("W2", 2, "FOREIGN", "Foreign Coauthor", "I-US", "US", ["US"]),
        _auth("W2", 3, "MIXED", "Mixed Author", "I-US", "US", ["US"]),
        _auth("W2", 4, "NO-INST", "No Institution", None, None),
    ]
    inputs = rx.RegionInputs(
        works,
        work_regions,
        authorships,
        [_inst("I-CA", "Canadian Institute", "CA", "education")],
    )

    export = rx.build_region_export("canada", "CA", inputs, "2026-11-26T00:00:00+00:00")
    indexed = {author["author_id"]: author for author in export.index["authors"]}

    assert set(indexed) == {"LOCAL", "MIXED"}
    assert set(export.author_files) == {"LOCAL", "MIXED"}
    assert indexed["LOCAL"]["work_ids"] == ["W1", "W2"]
    assert indexed["MIXED"]["work_ids"] == ["W1", "W2"]
    work_one = next(
        work for work in export.author_files["LOCAL"]["works"] if work["work_id"] == "W1"
    )
    assert work_one["authors"] == [
        {"id": "LOCAL", "name": "Local Author"},
        {"id": "FOREIGN", "name": "Foreign Coauthor"},
        {"id": "MIXED", "name": "Mixed Author"},
    ]
    assert "FOREIGN" not in export.author_files and "NO-INST" not in export.author_files


def test_output_is_deterministic_under_input_order():
    inputs = _region_inputs()
    first = rx.encode(_export(inputs).institutions)
    rng = random.Random(7)
    shuffled = rx.RegionInputs(
        works=rng.sample(inputs.works, len(inputs.works)),
        work_regions=rng.sample(inputs.work_regions, len(inputs.work_regions)),
        authorships=rng.sample(inputs.authorships, len(inputs.authorships)),
        institutions=rng.sample(inputs.institutions, len(inputs.institutions)),
    )
    assert rx.encode(_export(shuffled).institutions) == first
    assert rx.encode(_export().index) == rx.encode(_export(shuffled).index)


def test_encode_matches_california_json_format():
    data = rx.encode({"b": 1, "a": "é"})
    assert data == b'{"a":"\\u00e9","b":1}\n'


def test_write_then_compare_then_detect_drift(tmp_path):
    export = _export()
    out = tmp_path / "norway"
    sizes = rx.write_export(out, export)
    assert sum(sizes.values()) > 0
    assert rx.compare_export(out, export) == []
    assert rx.validate_structure(out) == []
    assert rx.existing_generated_at(out) == "2026-11-26T00:00:00+00:00"

    (out / "institution_works" / "I2.json").write_bytes(b"{}\n")
    assert rx.compare_export(out, export) == ["stale institution_works/I2.json"]
    (out / "institution_works" / "I9.json").write_bytes(b"{}\n")
    assert "unexpected institution_works/I9.json" in rx.compare_export(out, export)


def test_write_removes_stale_institution_work_files(tmp_path):
    out = tmp_path / "norway"
    rx.write_export(out, _export())
    (out / "institution_works" / "I99.json").write_bytes(b"{}\n")
    rx.write_export(out, _export())
    assert not (out / "institution_works" / "I99.json").exists()


def test_validate_structure_flags_a_changed_key(tmp_path):
    out = tmp_path / "norway"
    rx.write_export(out, _export())
    path = out / "institution_works" / "I1.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["works"][0].pop("screening_status")
    path.write_bytes(rx.encode(payload))
    assert any("work W" in p and "keys" in p for p in rx.validate_structure(out))


def test_read_inputs_filters_partition_files(tmp_path, monkeypatch):
    part = tmp_path / "global"
    part.mkdir()
    inputs = _region_inputs()
    pq.write_table(
        pa.Table.from_pylist(
            [
                {**w, "screening_status": "unscreened_query_hit", "is_retracted": False}
                for w in inputs.works
            ]
        ),
        part / "works.parquet",
    )
    pq.write_table(pa.Table.from_pylist(inputs.work_regions), part / "work_regions.parquet")
    pq.write_table(
        pa.Table.from_pylist(
            [
                {
                    **a,
                    "author_orcid": None,
                    "institution_name": "x",
                    "is_corresponding": False,
                    "raw_affiliation": None,
                    "institution_ror": None,
                    "institution_country": None,
                    "institution_type": None,
                    "author_countries": [],
                }
                for a in inputs.authorships
            ]
        ),
        part / "authorships.parquet",
    )
    pq.write_table(
        pa.Table.from_pylist(
            [
                {
                    "institution_id": r["institution_id"],
                    "display_name": r["display_name"],
                    "ror": r["ror"],
                    "country_code": r["country_code"],
                    "type": r["type"],
                    "works_n": 1,
                    "authors_n": 1,
                    "first_year": 2020,
                    "last_year": 2022,
                }
                for r in inputs.institutions
            ]
        ),
        part / "institutions.parquet",
    )
    raw_dir = _write_raw_pages(tmp_path / "raw", [])
    side_table = part / "work_raw_fields.parquet"
    side_table.touch()
    requested = {}

    def read_side_table(path, work_ids=None):
        requested["path"] = Path(path)
        requested["work_ids"] = set(work_ids or ())
        return {}

    monkeypatch.setattr(rx.global_partition, "read_work_raw_fields", read_side_table, raising=False)
    loaded = rx.read_inputs(part, "NO", raw_dir=raw_dir)
    assert requested == {"path": side_table, "work_ids": {"W1", "W2", "W5"}}
    assert sorted(w["work_id"] for w in loaded.works) == ["W1", "W2", "W5"]
    assert {a["work_id"] for a in loaded.authorships} == {"W1", "W2", "W5"}
    assert sorted(i["institution_id"] for i in loaded.institutions) == ["I1", "I2", "I3"]
    built = rx.build_region_export("norway", "NO", loaded, "2026-11-26T00:00:00+00:00")
    assert [w["work_id"] for w in built.index["works"]] == ["W1", "W2"]


def test_read_inputs_requires_raw_fields_side_table(tmp_path):
    part = tmp_path / "global"
    part.mkdir()
    with pytest.raises(
        FileNotFoundError, match="work raw-fields side table.*Rebuild the global partition"
    ):
        rx.read_inputs(part, "NO")


def test_side_table_and_raw_oracle_produce_identical_country_files(tmp_path, monkeypatch):
    part = tmp_path / "global"
    part.mkdir()
    inputs = _region_inputs()
    pq.write_table(
        pa.Table.from_pylist(
            [
                {**w, "screening_status": "unscreened_query_hit", "is_retracted": False}
                for w in inputs.works
            ]
        ),
        part / "works.parquet",
    )
    pq.write_table(pa.Table.from_pylist(inputs.work_regions), part / "work_regions.parquet")
    pq.write_table(
        pa.Table.from_pylist(
            [
                {
                    **a,
                    "author_orcid": None,
                    "institution_name": "x",
                    "is_corresponding": False,
                    "raw_affiliation": None,
                    "institution_ror": None,
                    "institution_country": None,
                    "institution_type": None,
                    "author_countries": [],
                }
                for a in inputs.authorships
            ]
        ),
        part / "authorships.parquet",
    )
    pq.write_table(
        pa.Table.from_pylist(
            [
                {**i, "works_n": 1, "authors_n": 1, "first_year": 2020, "last_year": 2022}
                for i in inputs.institutions
            ]
        ),
        part / "institutions.parquet",
    )
    raw_dir = _write_raw_pages(
        tmp_path / "raw",
        [
            {
                "id": "https://openalex.org/W1",
                "abstract_inverted_index": {"polymer": [0]},
                "topics": [{"display_name": "Marine litter"}],
                "primary_location": {"source": {"display_name": "Journal One"}},
                "open_access": {"is_oa": True, "oa_url": "https://oa.example/one"},
            },
            {"id": "https://openalex.org/W2", "abstract_inverted_index": {"recycled": [0]}},
            {"id": "https://openalex.org/W5"},
        ],
        fetched="2026-11-27T00:00:00Z",
    )
    oracle = rx.read_raw_fields(raw_dir, {"W1", "W2", "W5"})
    side_values = {
        work_id: {
            "abstract": value.abstract,
            "topic_names": list(value.topic_names),
            "primary_topic_name": value.primary_topic_name,
            "journal": value.journal,
            "is_oa": value.is_oa,
            "oa_url": value.oa_url,
            "first_seen": value.first_seen,
        }
        for work_id, value in oracle.items()
    }
    side_table = part / "work_raw_fields.parquet"
    side_table.touch()
    monkeypatch.setattr(
        rx.global_partition,
        "read_work_raw_fields",
        lambda path, work_ids=None: {
            wid: side_values[wid] for wid in (work_ids or ()) if wid in side_values
        },
        raising=False,
    )
    side_inputs = rx.read_inputs(part, "NO", raw_dir=tmp_path / "unused-raw")
    legacy_inputs = rx.replace(side_inputs, raw=oracle)
    side_export = rx.build_region_export("norway", "NO", side_inputs, "2026-11-27T00:00:00+00:00")
    legacy_export = rx.build_region_export(
        "norway", "NO", legacy_inputs, "2026-11-27T00:00:00+00:00"
    )
    assert set(side_export.files()) == set(legacy_export.files())
    assert {name: rx.encode(payload) for name, payload in side_export.files().items()} == {
        name: rx.encode(payload) for name, payload in legacy_export.files().items()
    }
    details = {row["work_id"]: row for row in side_export.works_detail["works"]}
    assert details["W1"]["journal"] == "Journal One"
    assert details["W1"]["domain_tags"] == legacy_export.works_detail["works"][0]["domain_tags"]
    assert details["W1"]["first_seen"] == "2026-11-27T00:00:00Z"


def test_cli_rejects_california_and_checks_without_partition(tmp_path, capsys):
    script = _script()
    assert script.main(["--region", "california", "--check"]) == 2
    out = tmp_path / "norway"
    absent = str(tmp_path / "absent")
    # No committed files yet: structure check fails.
    assert (
        script.main(
            ["--region", "norway", "--check", "--partition-dir", absent, "--out-dir", str(out)]
        )
        == 1
    )
    export = _export()
    rx.write_export(out, export)
    rx.write_bundle(out, export.index["generated_at"])
    # Committed files present, no partition: structure passes and the staleness check is skipped.
    assert (
        script.main(
            ["--region", "norway", "--check", "--partition-dir", absent, "--out-dir", str(out)]
        )
        == 0
    )
    assert "SKIP" in capsys.readouterr().out


def test_cli_writes_and_checks_with_sys_executable(tmp_path):
    part = tmp_path / "global"
    part.mkdir()
    inputs = _region_inputs()
    pq.write_table(
        pa.Table.from_pylist(
            [
                {**w, "screening_status": "unscreened_query_hit", "is_retracted": False}
                for w in inputs.works
            ]
        ),
        part / "works.parquet",
    )
    pq.write_table(pa.Table.from_pylist(inputs.work_regions), part / "work_regions.parquet")
    pq.write_table(
        pa.Table.from_pylist(
            [
                {
                    **a,
                    "author_orcid": None,
                    "institution_name": "x",
                    "is_corresponding": False,
                    "raw_affiliation": None,
                    "institution_ror": None,
                    "institution_country": None,
                    "institution_type": None,
                    "author_countries": [],
                }
                for a in inputs.authorships
            ]
        ),
        part / "authorships.parquet",
    )
    pq.write_table(
        pa.Table.from_pylist(
            [
                {
                    "institution_id": r["institution_id"],
                    "display_name": r["display_name"],
                    "ror": r["ror"],
                    "country_code": r["country_code"],
                    "type": r["type"],
                    "works_n": 1,
                    "authors_n": 1,
                    "first_year": 2020,
                    "last_year": 2022,
                }
                for r in inputs.institutions
            ]
        ),
        part / "institutions.parquet",
    )
    pq.write_table(
        pa.Table.from_pylist(
            [
                {
                    "work_id": work_id,
                    "abstract": None,
                    "topic_names": [],
                    "primary_topic_name": "",
                    "journal": None,
                    "is_oa": False,
                    "oa_url": None,
                    "first_seen": "",
                }
                for work_id in ("W1", "W2", "W5")
            ],
            schema=rx.global_partition.WORK_RAW_FIELDS_SCHEMA,
        ),
        part / "work_raw_fields.parquet",
    )
    out = tmp_path / "norway"
    base = [
        sys.executable,
        str(SCRIPT_PATH),
        "--region",
        "norway",
        "--partition-dir",
        str(part),
        "--out-dir",
        str(out),
    ]
    raw_dir = _write_raw_pages(tmp_path / "raw", [])
    base += ["--raw-dir", str(raw_dir)]
    write = subprocess.run(base, capture_output=True, text=True, check=False, cwd=REPO_ROOT)
    assert write.returncode == 0, write.stderr
    check = subprocess.run(
        [*base, "--check"], capture_output=True, text=True, check=False, cwd=REPO_ROOT
    )
    assert check.returncode == 0, check.stdout + check.stderr
    assert "PASS" in check.stdout and "SKIP" not in check.stdout


@pytest.mark.parametrize("slug", ["norway", "belgium"])
def test_committed_region_payloads_are_valid(slug):
    folder = REPO_ROOT / "site" / "data" / slug
    if not (folder / "institutions.json").is_file():
        pytest.skip("committed region export not present")
    assert rx.validate_structure(folder) == []
    assert rx.existing_generated_at(folder)


def test_budget_constant_is_twenty_megabytes():
    assert rx.REGION_BUDGET_BYTES == 20_000_000


# GP-4: domain and facet tags from the reference labeller (title + abstract + topic names).
TAG_TAXONOMY = {"domain_tags": [{"id": "fixture_tag", "seed_concepts": ["fixture polymer"]}]}


def _write_raw_pages(raw_dir, records, fetched="2026-02-01T00:00:00Z"):
    """A raw store with one gzip page: a page_header line, then one OpenAlex-style work per line."""
    pages = raw_dir / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    header = {
        "record_type": "page_header",
        "fetched_utc": fetched,
        "query_version": "v1",
        "query_hash": "h1",
    }
    name = f"{fetched[:4]}_{len(list(pages.glob('*')))}.jsonl.gz"
    with gzip.open(pages / name, "wt", encoding="utf-8") as out:
        out.write(json.dumps(header) + "\n")
        for record in records:
            out.write(json.dumps(record) + "\n")
    return raw_dir


def _tag_inputs(raw):
    works = [_work("W1", 2021, "Plastic debris survey"), _work("W2", 2021, "Other topic")]
    work_regions = [
        {
            "work_id": w,
            "region_kind": "country",
            "region_code": "NO",
            "basis": "institution_country",
        }
        for w in ("W1", "W2")
    ]
    authorships = [_auth("W1", 1, "A1", "Ada One", "I1"), _auth("W2", 1, "A1", "Ada One", "I1")]
    institutions = [_inst("I1", "Norwegian Uni", "NO", "education")]
    return rx.RegionInputs(
        works,
        work_regions,
        authorships,
        institutions,
        raw=raw,
        query_config={},
        taxonomy=TAG_TAXONOMY,
    )


def test_tags_come_from_the_labeller_abstract_and_roll_up_to_authors_and_institutions():
    abstract = rx.RawWorkFields(abstract="A fixture polymer was sampled in the fjord.")
    export = rx.build_region_export(
        "norway", "NO", _tag_inputs({"W1": abstract}), "2026-11-26T00:00:00+00:00"
    )
    by_id = {w["work_id"]: w for w in export.index["works"]}
    # The title alone does not trigger the tag; the abstract does.
    assert by_id["W1"]["domain_tags"] == ["fixture_tag"]
    assert by_id["W2"]["domain_tags"] == []
    assert by_id["W1"]["screening_status"] == SCREENING_STATUS
    assert export.institutions["institutions"][0]["domain_tags"] == ["fixture_tag"]
    author = next(a for a in export.index["authors"] if a["author_id"] == "A1")
    assert author["domain_tags"] == ["fixture_tag"]
    # Abstracts are used in memory only: never in any region payload.
    text = json.dumps([export.index, export.institutions, export.institution_works])
    assert "fjord" not in text and "fixture polymer" not in text
    assert {w["abstract"] for w in export.institution_works["I1"]["works"]} == {None}


def test_tag_matching_uses_topic_names_too():
    raw = {"W1": rx.RawWorkFields(topic_names=("Fixture polymer science",))}
    export = rx.build_region_export("norway", "NO", _tag_inputs(raw), "2026-11-26T00:00:00+00:00")
    assert {w["work_id"]: w["domain_tags"] for w in export.index["works"]}["W1"] == ["fixture_tag"]


def test_read_raw_fields_keeps_the_latest_page_and_decodes_the_abstract(tmp_path):
    raw_dir = tmp_path / "raw"
    _write_raw_pages(
        raw_dir,
        [{"id": "https://openalex.org/W1", "abstract_inverted_index": {"old": [0]}}],
        fetched="2026-01-01T00:00:00Z",
    )
    _write_raw_pages(
        raw_dir,
        [
            {
                "id": "https://openalex.org/W1",
                "abstract_inverted_index": {"Plastic": [1], "A": [0]},
                "topics": [{"id": "https://openalex.org/T1", "display_name": "Marine litter"}],
                "primary_topic": {"display_name": "Ocean plastics"},
            },
            {"id": "https://openalex.org/W9", "abstract_inverted_index": {"x": [0]}},
        ],
        fetched="2026-02-01T00:00:00Z",
    )
    found = rx.read_raw_fields(raw_dir, {"W1", "W2"})
    assert found == {
        "W1": rx.RawWorkFields(
            abstract="A Plastic",
            topic_names=("Marine litter",),
            primary_topic_name="Ocean plastics",
        )
    }


def test_read_raw_fields_keeps_earliest_post_baseline_time_and_latest_metadata(tmp_path):
    raw_dir = tmp_path / "raw"
    _write_raw_pages(
        raw_dir,
        [
            {
                "id": "https://openalex.org/W1",
                "primary_location": {"source": {"display_name": "Baseline journal"}},
                "open_access": {"is_oa": False},
            },
            {"id": "https://openalex.org/W2"},
        ],
        fetched="2026-11-25T23:59:59Z",
    )
    _write_raw_pages(
        raw_dir,
        [
            {
                "id": "https://openalex.org/W1",
                "primary_location": {"source": {"display_name": "Latest journal"}},
                "open_access": {"is_oa": True, "oa_url": "https://oa.example/latest"},
            },
            {"id": "https://openalex.org/W2"},
            {"id": "https://openalex.org/W3"},
        ],
        fetched="2026-11-26T00:00:00+00:00",
    )
    _write_raw_pages(
        raw_dir,
        [
            {
                "id": "https://openalex.org/W1",
                "primary_location": {"source": {"display_name": "Latest journal"}},
                "open_access": {"is_oa": True, "oa_url": "https://oa.example/latest"},
            }
        ],
        fetched="2026-11-27T12:30:00+00:00",
    )

    found = rx.read_raw_fields(raw_dir, {"W1", "W2", "W3"})
    assert found["W1"].first_seen == ""  # baseline work is not marked as newly added
    assert found["W1"].journal == "Latest journal"
    assert found["W1"].is_oa is True
    assert found["W1"].oa_url == "https://oa.example/latest"
    assert found["W2"].first_seen == ""  # its earliest page is the backfill boundary's predecessor
    assert found["W3"].first_seen == "2026-11-26T00:00:00+00:00"


def test_read_raw_fields_canonicalizes_tombstones_and_keeps_page_semantics(tmp_path):
    raw_dir = tmp_path / "data" / "raw" / "openalex_global"
    _write_raw_pages(
        raw_dir,
        [
            {
                "id": "https://openalex.org/W1",
                "primary_location": {"source": {"display_name": "Alias journal"}},
            },
            {"id": "https://openalex.org/W9", "abstract_inverted_index": {"gone": [0]}},
        ],
        fetched="2026-11-26T00:00:00Z",
    )
    _write_raw_pages(
        raw_dir,
        [
            {
                "id": "https://openalex.org/W2",
                "primary_location": {"source": {"display_name": "Latest journal"}},
                "abstract_inverted_index": {"latest": [0]},
            }
        ],
        fetched="2026-11-27T00:00:00Z",
    )
    tombstone_dir = tmp_path / "data" / "interim" / "global_refresh"
    tombstone_dir.mkdir(parents=True)
    (tombstone_dir / "tombstones.json").write_text(
        json.dumps(
            {
                "schema": "global-tombstones.v1",
                "removed": {"W1": {"alias_of": "W2"}, "W9": {"reason": "deleted"}},
            }
        ),
        encoding="utf-8",
    )

    found = rx.read_raw_fields(raw_dir, {"W2"})

    assert found == {
        "W2": rx.RawWorkFields(
            abstract="latest",
            journal="Latest journal",
            first_seen="2026-11-26T00:00:00Z",
        )
    }


def test_post_baseline_first_seen_reaches_region_detail_rows():
    raw = {
        "W1": rx.RawWorkFields(
            journal="Journal A",
            is_oa=True,
            oa_url="https://oa.example/a",
            first_seen="2026-11-26T04:00:00+00:00",
        )
    }
    export = rx.build_region_export("norway", "NO", _tag_inputs(raw), "2026-11-26T00:00:00+00:00")
    detail = {row["work_id"]: row for row in export.works_detail["works"]}
    assert detail["W1"]["first_seen"] == "2026-11-26T04:00:00+00:00"
    assert detail["W2"]["first_seen"] == ""


def test_works_detail_rows_match_the_evidence_table_shape(tmp_path):
    export = _export()
    detail = export.works_detail
    assert detail is not None
    assert detail["schema_version"] == CA_SCHEMA_VERSION
    rows = detail["works"]
    assert rows
    assert all(set(row) == rx.WORKS_DETAIL_ROW_KEYS for row in rows)
    # Region works are unscreened: no relevance review, no abstract text, no OA or CA-only fields.
    assert all(row["plastic_related"] is None and row["has_abstract"] is False for row in rows)
    assert all(
        row["is_oa"] is False and row["oa_url"] == "" and row["ca_led"] is False for row in rows
    )
    assert [row["work_id"] for row in rows] == sorted(row["work_id"] for row in rows)
    assert set(detail) == {"schema_version", "works"}


def test_write_bundle_and_detail_validation(tmp_path):
    export = _export()
    out = tmp_path / "norway"
    rx.write_export(out, export)
    assert rx.validate_structure(out) == []
    (out / rx.WORKS_DETAIL_FILE).unlink()
    assert rx.validate_structure(out) == [f"missing {rx.WORKS_DETAIL_FILE}"]
    rx.write_export(out, export)

    rx.write_bundle(out, export.index["generated_at"])
    manifest = json.loads((out / "bundle" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["n_works"] == len(export.index["works"])
    assert (out / "bundle" / "works_index.json").is_file()
    assert (out / "bundle" / "facets.bin").is_file()


def test_raw_fields_take_journal_and_oa_url_with_the_normalize_rules(tmp_path):
    raw_dir = tmp_path / "raw"
    _write_raw_pages(
        raw_dir,
        [
            {  # journal from the primary location; OA link from open_access
                "id": "https://openalex.org/W1",
                "primary_location": {"source": {"display_name": "Journal A"}},
                "open_access": {"is_oa": True, "oa_url": "https://oa.example/a"},
            },
            {  # no open_access: the best OA location's landing page, work-level is_oa
                "id": "https://openalex.org/W2",
                "is_oa": True,
                "primary_location": {"source": {"display_name": "Journal B"}},
                "best_oa_location": {"landing_page_url": "https://land.example/b"},
            },
            {"id": "https://openalex.org/W3"},  # nothing: journal, OA link and flag absent
        ],
    )
    found = rx.read_raw_fields(raw_dir, {"W1", "W2", "W3"})
    assert (found["W1"].journal, found["W1"].is_oa, found["W1"].oa_url) == (
        "Journal A",
        True,
        "https://oa.example/a",
    )
    assert (found["W2"].journal, found["W2"].is_oa, found["W2"].oa_url) == (
        "Journal B",
        True,
        "https://land.example/b",
    )
    assert (found["W3"].journal, found["W3"].is_oa, found["W3"].oa_url) == (None, False, None)


def test_journal_and_oa_url_reach_author_files_and_detail_but_not_the_index():
    raw = {
        "W1": rx.RawWorkFields(journal="Journal A", is_oa=True, oa_url="https://oa.example/a"),
        "W2": rx.RawWorkFields(),
    }
    export = rx.build_region_export("norway", "NO", _tag_inputs(raw), "2026-11-26T00:00:00+00:00")
    works = {w["work_id"]: w for w in export.author_files["A1"]["works"]}
    assert works["W1"]["journal"] == "Journal A" and works["W1"]["oa_url"] == "https://oa.example/a"
    assert "journal" not in works["W2"] and "oa_url" not in works["W2"]
    assert all("journal" not in w and "is_oa" not in w for w in export.index["works"])
    full = {w["work_id"]: w for w in export.institution_works["I1"]["works"]}
    assert full["W1"]["is_oa"] is True and full["W2"]["is_oa"] is False
    detail = {r["work_id"]: r for r in export.works_detail["works"]}
    assert detail["W1"]["journal"] == "Journal A" and detail["W1"]["is_oa"] is True
    assert detail["W1"]["oa_url"] == "https://oa.example/a" and detail["W2"]["oa_url"] == ""


def _abstract_inputs(raw):
    ids = ("W1", "W2", "W3")
    works = [_work(w, 2021, f"Paper {w}") for w in ids]
    work_regions = [
        {
            "work_id": w,
            "region_kind": "country",
            "region_code": "NO",
            "basis": "institution_country",
        }
        for w in ids
    ]
    authorships = [_auth(w, 1, "A1", "Ada One", "I1") for w in ids]
    institutions = [_inst("I1", "Norwegian Uni", "NO", "education")]
    return rx.RegionInputs(
        works,
        work_regions,
        authorships,
        institutions,
        raw=raw,
        query_config={},
        taxonomy=TAG_TAXONOMY,
    )


def _abstract_export(monkeypatch, shared=("W1",)):
    raw = {
        "W1": rx.RawWorkFields(abstract="Shared text that belongs to another paper."),
        "W2": rx.RawWorkFields(abstract="   "),
        "W3": rx.RawWorkFields(abstract="  Write to ada.one@example.org for the data.  "),
    }
    monkeypatch.setattr(rx, "misattached_abstract_ids", lambda rows: set(shared))
    return rx.build_region_export(
        "norway", "NO", _abstract_inputs(raw), "2026-11-26T00:00:00+00:00"
    )


def test_abstracts_file_excludes_shared_and_empty_and_redacts_contacts(monkeypatch):
    export = _abstract_export(monkeypatch)
    assert export.abstracts == {
        "schema_version": CA_SCHEMA_VERSION,
        "abstracts": {"W3": "Write to [email removed] for the data."},
    }
    assert export.files()["work_text/abstracts.json"] is export.abstracts
    detail = {r["work_id"]: r["has_abstract"] for r in export.works_detail["works"]}
    assert detail == {"W1": False, "W2": False, "W3": True}


def test_abstracts_file_is_written_with_the_california_encoding(tmp_path, monkeypatch):
    export = _abstract_export(monkeypatch)
    out = tmp_path / "norway"
    rx.write_export(out, export)
    data = (out / "work_text" / "abstracts.json").read_bytes()
    assert data == rx.encode(export.abstracts)
    assert data.endswith(b"\n") and b"\r" not in data and data.isascii()
    assert json.loads(data) == {
        "schema_version": CA_SCHEMA_VERSION,
        "abstracts": {"W3": "Write to [email removed] for the data."},
    }
    assert rx.compare_export(out, export) == []
    assert rx.validate_structure(out) == []


def test_no_top_level_file_gains_an_abstract_key(monkeypatch):
    export = _abstract_export(monkeypatch)
    for rel in ("institutions.json", "index.json", "works_detail.json"):
        payload = export.files()[rel]
        assert "abstract" not in payload, rel
        rows = payload.get("works", [])
        assert all("abstract" not in row for row in rows), rel
    assert "abstract" not in export.index["works"][0]


def test_abstracts_file_is_checked_for_missing_and_stale(tmp_path, monkeypatch):
    export = _abstract_export(monkeypatch)
    out = tmp_path / "norway"
    rx.write_export(out, export)
    path = out / "work_text" / "abstracts.json"
    path.write_bytes(b'{"abstracts":{}}\n')
    assert rx.compare_export(out, export) == ["stale work_text/abstracts.json"]
    path.unlink()
    assert rx.compare_export(out, export) == ["missing work_text/abstracts.json"]
    assert rx.validate_structure(out) == ["missing work_text/abstracts.json"]
    rx.write_export(out, export)
    assert rx.compare_export(out, export) == []
