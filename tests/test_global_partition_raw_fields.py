"""Raw-field partition output parity with the region export oracle."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from atlas.build.region_export import raw_fields_from_row, read_raw_fields
from atlas.ingest.global_partition import (
    WORK_RAW_FIELDS_FILE,
    WORK_RAW_FIELDS_SCHEMA,
    build_partition,
    check_outputs,
    read_work_raw_fields,
)


def _header(fetched_utc: str | None) -> dict[str, Any]:
    return {
        "record_type": "page_header",
        "query_version": "test",
        "query_hash": "fields",
        "fetched_utc": fetched_utc,
    }


def _record(work_id: str, marker: str) -> dict[str, Any]:
    return {
        "id": f"https://openalex.org/{work_id}",
        "title": marker,
        "abstract_inverted_index": {},
        "topics": [{"id": "https://openalex.org/T1", "display_name": f"topic {marker}"}],
        "primary_topic": {"display_name": f"primary {marker}"},
        "primary_location": {"source": {"display_name": f"journal {marker}"}},
        "best_oa_location": {"landing_page_url": f"https://example.org/{marker}"},
        "open_access": {"is_oa": True, "oa_url": f"https://oa.example/{marker}"},
        "counts_by_year": [
            {"year": 2024, "cited_by_count": 4},
            {"year": 2022, "cited_by_count": 2},
            {"year": "2023", "cited_by_count": 3},
            {"year": 2025, "cited_by_count": "5"},
        ],
    }


def _write_page(raw_dir: Path, name: str, fetched_utc: str | None, rows: list[dict]) -> None:
    pages = raw_dir / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(_header(fetched_utc)), *(json.dumps(row) for row in rows)]
    with gzip.open(pages / name, "wt", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def _fixture(raw_dir: Path) -> None:
    # Filename order picks z-page for the partition winner. Fetch-time order picks a-page
    # for the raw-field winner, exactly as region_export.read_raw_fields does.
    _write_page(
        raw_dir,
        "a-latest.jsonl.gz",
        "2026-12-03T02:00:00Z",
        [_record("W1", "fetch-latest"), _record("W4", "fetch-latest")],
    )
    _write_page(
        raw_dir,
        "z-filename-winner.jsonl.gz",
        "2026-12-01T00:00:00-05:00",
        [
            _record("W1", "alias-older"),
            _record("W1", "alias-duplicate-last"),
            _record("W9", "alias-chain"),
            _record("W3", "deleted"),
        ],
    )
    _write_page(raw_dir, "b-baseline.jsonl.gz", "2026-11-25T23:59:59Z", [_record("W4", "baseline")])
    _write_page(raw_dir, "m-malformed.jsonl.gz", "not-a-date", [_record("W5", "malformed")])
    _write_page(raw_dir, "n-missing.jsonl.gz", None, [_record("W6", "missing")])
    tombstones = raw_dir.parent.parent / "interim" / "global_refresh" / "tombstones.json"
    tombstones.parent.mkdir(parents=True, exist_ok=True)
    tombstones.write_text(
        json.dumps(
            {
                "schema": "global-tombstones.v1",
                "revision_id": "fixture",
                "removed": {
                    "W1": {"reason": "merged", "alias_of": "W9"},
                    "W9": {"reason": "merged", "alias_of": "W2"},
                    "W3": {"reason": "deleted", "alias_of": None},
                },
            }
        ),
        encoding="utf-8",
    )


def test_raw_fields_table_matches_fetch_order_oracle_with_aliases_and_tombstones(
    tmp_path: Path,
) -> None:
    raw_dir = tmp_path / "data" / "raw" / "openalex_global"  # tombstones stay in tmp_path
    _fixture(raw_dir)
    out = tmp_path / "partition"
    result = build_partition(raw_dir, out)

    expected = read_raw_fields(raw_dir, {"W2", "W4", "W5", "W6"})
    actual = read_work_raw_fields(result.work_raw_fields_path)
    for work_id, fields in expected.items():
        assert actual[work_id] == {
            "work_id": work_id,
            "abstract": fields.abstract,
            "topic_names": list(fields.topic_names),
            "primary_topic_name": fields.primary_topic_name,
            "journal": fields.journal,
            "is_oa": fields.is_oa,
            "oa_url": fields.oa_url,
            "first_seen": fields.first_seen,
            "cited_by_year": [
                {"year": year, "count": count} for year, count in fields.cited_by_year
            ],
        }

    assert set(actual) == {row["work_id"] for row in pq.read_table(result.works_path).to_pylist()}
    assert actual["W2"]["journal"] == "journal fetch-latest"
    assert actual["W2"]["first_seen"] == "2026-12-01T00:00:00-05:00"
    assert actual["W2"]["cited_by_year"] == [
        {"year": 2022, "count": 2},
        {"year": 2024, "count": 4},
    ]
    assert raw_fields_from_row(actual["W2"]).cited_by_year == ((2022, 2), (2024, 4))
    assert actual["W4"]["first_seen"] == ""
    assert actual["W5"]["first_seen"] == ""
    assert actual["W6"]["first_seen"] == ""
    assert "W3" not in actual
    assert pq.read_table(result.work_raw_fields_path).schema.equals(
        WORK_RAW_FIELDS_SCHEMA, check_metadata=False
    )
    assert check_outputs(out) == []


def test_raw_fields_table_is_byte_deterministic_and_reader_filters_ids(tmp_path: Path) -> None:
    raw_dir = tmp_path / "data" / "raw" / "openalex_global"  # tombstones stay in tmp_path
    _fixture(raw_dir)
    first = build_partition(raw_dir, tmp_path / "first")
    second = build_partition(raw_dir, tmp_path / "second")
    first_path = first.work_raw_fields_path
    second_path = second.work_raw_fields_path
    assert first_path is not None and second_path is not None
    assert first_path.read_bytes() == second_path.read_bytes()
    assert set(read_work_raw_fields(first_path, {"W2"})) == {"W2"}
    assert WORK_RAW_FIELDS_FILE == "work_raw_fields.parquet"


def test_partition_check_rejects_missing_or_invalid_raw_fields_table(tmp_path: Path) -> None:
    raw_dir = tmp_path / "data" / "raw" / "openalex_global"  # tombstones stay in tmp_path
    _fixture(raw_dir)
    out = tmp_path / "partition"
    build_partition(raw_dir, out)
    raw_fields = out / WORK_RAW_FIELDS_FILE
    raw_fields.unlink()
    assert any(
        "missing" in problem and WORK_RAW_FIELDS_FILE in problem for problem in check_outputs(out)
    )
    raw_fields.write_bytes(b"not parquet")
    assert any("work_raw_fields" in problem for problem in check_outputs(out))


def test_reader_accepts_legacy_eight_column_raw_fields_parquet(tmp_path: Path) -> None:
    legacy_schema = pa.schema(list(WORK_RAW_FIELDS_SCHEMA)[:-1])
    path = tmp_path / "legacy.parquet"
    pq.write_table(
        pa.Table.from_pylist(
            [
                {
                    "work_id": "W1",
                    "abstract": None,
                    "topic_names": [],
                    "primary_topic_name": "",
                    "journal": None,
                    "is_oa": False,
                    "oa_url": None,
                    "first_seen": "",
                }
            ],
            schema=legacy_schema,
        ),
        path,
    )
    assert read_work_raw_fields(path)["W1"]["cited_by_year"] is None
