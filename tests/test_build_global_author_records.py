from __future__ import annotations

import pyarrow as pa
import pyarrow.parquet as pq

from atlas.ingest import author_metrics
from scripts import build_global_author_records as builder


def _partition(path):
    path.mkdir()
    pq.write_table(
        pa.table(
            {
                "work_id": ["W1", "W1", "W2", "W3", "W3", "W4", "W1", "W2"],
                "author_id": ["A001", "A001", "A001", "A001", "A001", "A002", "A003", "A003"],
                "author_name": [
                    "Alex",
                    "Alex",
                    "Alex",
                    "A. Example",
                    "A. Example",
                    "Solo",
                    "Duo",
                    "Duo",
                ],
                "institution_id": ["I1", "I2", "I1", "I3", "I4", "I5", "I6", "I6"],
            }
        ),
        path / "authorships.parquet",
    )
    pq.write_table(
        pa.table(
            {
                "work_id": ["W1", "W2", "W3", "W4"],
                "cited_by_count": [2, 5, 7, 10],
                "publication_year": [2018, 2020, 2022, 2024],
                "primary_topic_name": ["Marine", "Marine", "Policy", "Health"],
            }
        ),
        path / "works.parquet",
    )
    pq.write_table(
        pa.table(
            {
                "work_id": ["W1", "W2", "W3", "W4"],
                "region_kind": ["country"] * 4,
                "region_code": ["NO", "US", "NO", "GB"],
            }
        ),
        path / "work_regions.parquet",
    )
    return path


def test_builds_deterministic_author_fields_from_fixture(tmp_path):
    partition = _partition(tmp_path / "global")
    metrics = tmp_path / "metrics.json"
    author_metrics.write_cache(
        metrics,
        {"A001": {"h_index": 6, "cited_by_count": 50, "fetched_at": "2026-11-28"}},
        "2026-11-28",
        schema=author_metrics.SCHEMA,
    )
    rows = builder.build_records(partition, metrics)
    assert [row["author_id"] for row in rows] == ["A001"]
    row = rows[0]
    assert row == {
        "author_id": "A001",
        "name": "Alex",
        "works_count": 3,
        "citations_sum": 14,
        "first_year": 2018,
        "last_year": 2022,
        "top_topics": ["Marine", "Policy"],
        "countries": ["NO", "US"],
        "last_institution_ids": ["I3", "I4"],
        "h_index": 6,
        "cited_by_count": 50,
        "metrics_fetched_at": "2026-11-28",
        "counts_by_year": [],
    }


def test_min_works_one_includes_one_and_two_work_authors(tmp_path):
    partition = _partition(tmp_path / "global")
    metrics = tmp_path / "metrics.json"
    author_metrics.write_cache(metrics, {}, "2026-11-28", schema=author_metrics.SCHEMA)

    rows = builder.build_records(partition, metrics, min_works=1)

    assert [(row["author_id"], row["works_count"]) for row in rows] == [
        ("A001", 3),
        ("A002", 1),
        ("A003", 2),
    ]
    path = tmp_path / "author_records_thin.parquet"
    pq.write_table(pa.Table.from_pylist(rows, schema=builder.SCHEMA), path)
    assert builder.check_records(path, min_works=1) == []
    assert builder.main(["--output", str(path), "--min-works", "1", "--check"]) == 0


def test_check_accepts_valid_output_and_rejects_schema_count_and_year_issues(tmp_path):
    path = tmp_path / "records.parquet"
    valid = {
        "author_id": "A001",
        "name": "N",
        "works_count": 3,
        "citations_sum": 1,
        "first_year": 2001,
        "last_year": 2002,
        "top_topics": [],
        "countries": [],
        "last_institution_ids": [],
        "h_index": None,
        "cited_by_count": None,
        "metrics_fetched_at": None,
    }
    pq.write_table(pa.Table.from_pylist([valid], schema=builder.SCHEMA), path)
    assert builder.check_records(path) == []
    broken = {**valid, "works_count": 2, "first_year": 2020, "last_year": 2000}
    pq.write_table(pa.Table.from_pylist([broken], schema=builder.SCHEMA), path)
    assert builder.check_records(path) == [
        "works_count is below min_works=3",
        "first_year is after last_year",
    ]
    pq.write_table(pa.table({"author_id": ["A001"]}), path)
    assert "schema differs" in builder.check_records(path)[0]


def test_check_detects_duplicate_ids(tmp_path):
    path = tmp_path / "records.parquet"
    row = {
        "author_id": "A001",
        "name": None,
        "works_count": 3,
        "citations_sum": 0,
        "first_year": None,
        "last_year": None,
        "top_topics": [],
        "countries": [],
        "last_institution_ids": [],
        "h_index": None,
        "cited_by_count": None,
        "metrics_fetched_at": None,
    }
    pq.write_table(pa.Table.from_pylist([row, row], schema=builder.SCHEMA), path)
    assert "duplicate author_id values" in builder.check_records(path)
