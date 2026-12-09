from __future__ import annotations

import csv
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from atlas.grant_relevance_review import HEADER
from scripts.build_national_relevance_queue import _append_rows, national_pending_rows


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _parquet(path: Path, rows: list[dict[str, object]]) -> None:
    table = (
        pa.Table.from_pylist(rows)
        if rows
        else pa.table(
            {
                "grant_key": pa.array([], type=pa.string()),
                "title": pa.array([], type=pa.string()),
                "abstract": pa.array([], type=pa.string()),
            }
        )
    )
    pq.write_table(table, path)


def test_queue_adds_only_abstract_strong_term_and_is_idempotent(tmp_path: Path) -> None:
    national = tmp_path / "national"
    national.mkdir()
    _parquet(
        national / "usaspending.parquet",
        [
            {
                "grant_key": "strong1",
                "title": "Capitalization assistance",
                "abstract": "Microplastics are listed among emerging contaminants.",
            },
            {
                "grant_key": "title01",
                "title": "Microplastic monitoring project",
                "abstract": "A brief program description.",
            },
            {
                "grant_key": "weak001",
                "title": "Water planning grant",
                "abstract": "Plastic recycling is discussed as background context.",
            },
        ],
    )
    for source in ("nih_reporter", "nsf_awards"):
        _parquet(national / f"{source}.parquet", [])

    csv_path = tmp_path / "grant_relevance.csv"
    existing = {
        "grant_key": "existing",
        "plastic_related": "false",
        "assist_plastic_related": "",
        "confidence": "low",
        "reason": "pre-existing owner row",
        "reviewer": "SC",
        "reviewed_at": "2026-12-01",
        "owner_review": "pending",
    }
    _write_csv(csv_path, [existing])
    original = csv_path.read_bytes()

    rows = national_pending_rows(national, csv_path, Path("config/queries.yml"))

    assert [row["grant_key"] for row in rows] == ["strong1"]
    assert rows[0] == {
        "grant_key": "strong1",
        "plastic_related": "true",
        "assist_plastic_related": "",
        "confidence": "low",
        "reason": "national: strong term in description only",
        "reviewer": "",
        "reviewed_at": "",
        "owner_review": "pending",
    }
    # Existing row bytes remain exactly as they were when new rows are appended.
    assert csv_path.read_bytes() == original

    _append_rows(csv_path, rows)
    after_first_append = csv_path.read_bytes()
    assert national_pending_rows(national, csv_path, Path("config/queries.yml")) == []
    assert csv_path.read_bytes() == after_first_append
    assert csv_path.read_bytes().startswith(original)


def test_owner_reviewed_or_existing_key_is_not_added(tmp_path: Path) -> None:
    national = tmp_path / "national"
    national.mkdir()
    candidate = {
        "grant_key": "reviewed1",
        "title": "General water project",
        "abstract": "Microplastics appear in the description.",
    }
    for source in ("usaspending", "nih_reporter", "nsf_awards"):
        _parquet(national / f"{source}.parquet", [candidate] if source == "usaspending" else [])
    csv_path = tmp_path / "grant_relevance.csv"
    _write_csv(
        csv_path,
        [
            {
                "grant_key": "reviewed1",
                "plastic_related": "false",
                "assist_plastic_related": "",
                "confidence": "low",
                "reason": "owner decision remains untouched",
                "reviewer": "SC",
                "reviewed_at": "2026-12-01",
                "owner_review": "changed",
            }
        ],
    )
    before = csv_path.read_bytes()

    assert national_pending_rows(national, csv_path, Path("config/queries.yml")) == []
    assert csv_path.read_bytes() == before
