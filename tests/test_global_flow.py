"""Synthetic-fixture tests for the global-flow-v1 screening flow (no real data)."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.build.global_flow import SCHEMA, build_flow, comparable, encode, tally_raw_pages

HEADER = {
    "record_type": "page_header",
    "query_version": "plastic-v3.1",
    "query_hash": "abc",
}


def _work(work_id: str | None) -> dict:
    return {"id": f"https://openalex.org/{work_id}" if work_id else None}


def _write_page(raw: Path, name: str, fetched: str, works: list[dict]) -> None:
    pages = raw / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({**HEADER, "fetched_utc": fetched})]
    lines += [json.dumps(work) for work in works]
    with gzip.open(pages / name, "wt", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def _write_partition(out: Path, work_ids: list[str], authorships: list[tuple[str, list[str]]]):
    out.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"work_id": work_ids}), out / "works.parquet")
    pq.write_table(
        pa.table(
            {
                "work_id": [work for work, _ in authorships],
                "author_countries": pa.array(
                    [countries for _, countries in authorships], type=pa.list_(pa.string())
                ),
            }
        ),
        out / "authorships.parquet",
    )


@pytest.fixture()
def store(tmp_path: Path) -> tuple[Path, Path]:
    raw = tmp_path / "data" / "raw" / "openalex_global"
    partition = tmp_path / "data" / "processed" / "global"
    tombstones = tmp_path / "data" / "interim" / "global_refresh" / "tombstones.json"
    tombstones.parent.mkdir(parents=True)
    tombstones.write_text(
        json.dumps(
            {
                "schema": "global-tombstones.v1",
                "removed": {"W3": {}, "W9": {"alias_of": "W1"}},
            }
        ),
        encoding="utf-8",
    )
    _write_page(
        raw,
        "1950_00001.jsonl.gz",
        "2026-11-20T10:00:00+00:00",
        [_work("W1"), _work(None), _work("W3")],
    )
    _write_page(
        raw,
        "1951_00001.jsonl.gz",
        "2026-11-25T11:00:00+00:00",
        [_work("W1"), _work("W9"), _work("W4")],
    )
    _write_partition(
        partition,
        ["W1", "W4"],
        [("W1", ["US"]), ("W1", []), ("W4", [])],
    )
    return raw, partition


def test_tally_applies_partition_rules(store: tuple[Path, Path]) -> None:
    raw, _ = store
    tally = tally_raw_pages(raw)
    assert tally.pages == 2
    assert tally.records == 6
    assert tally.removed == 2  # tombstoned W3 and the record with no OpenAlex ID
    assert tally.kept == 4
    assert tally.work_ids == {"W1", "W4"}
    assert tally.as_of is not None and tally.as_of.isoformat() == "2026-11-25"


def test_steps_are_consecutive_differences(store: tuple[Path, Path]) -> None:
    raw, partition = store
    payload = build_flow(raw, partition, generated_at="2026-12-08T00:00:00Z")
    steps = payload["steps"]
    values = [step["value"] for step in steps]
    assert values == [6, 4, 2, 1]
    for current, following in zip(steps, steps[1:], strict=False):
        assert current["out"] is not None
        assert current["value"] - current["out"]["value"] == following["value"]
    assert steps[-1]["out"] is None
    assert [step["out"]["value"] for step in steps[:-1]] == [2, 2, 1]


def test_payload_schema(store: tuple[Path, Path]) -> None:
    raw, partition = store
    payload = build_flow(raw, partition, generated_at="2026-12-08T00:00:00Z")
    assert payload["schema"] == SCHEMA == "global-flow-v1"
    assert set(payload) == {
        "schema",
        "generated_at",
        "as_of",
        "query_version",
        "steps",
        "method",
    }
    assert payload["query_version"] == "plastic-v3.1"
    assert isinstance(payload["method"], str) and payload["method"]
    for step in payload["steps"]:
        assert set(step) == {"id", "label", "note", "value", "out"}
        assert isinstance(step["value"], int)
        assert step["note"] is None or isinstance(step["note"], str)
        if step["out"] is not None:
            assert set(step["out"]) == {"label", "value"}
            assert isinstance(step["out"]["value"], int)


def test_world_total_must_match(store: tuple[Path, Path]) -> None:
    raw, partition = store
    with pytest.raises(ValueError, match="differ from published"):
        build_flow(raw, partition, world_total=99)
    payload = build_flow(raw, partition, world_total=2)
    assert payload["steps"][2]["value"] == 2


def test_partition_must_match_raw_store(store: tuple[Path, Path]) -> None:
    raw, partition = store
    _write_partition(partition, ["W1"], [("W1", ["US"])])
    with pytest.raises(ValueError, match="rebuild the partition"):
        build_flow(raw, partition)


def test_comparable_ignores_generated_at_only(store: tuple[Path, Path]) -> None:
    raw, partition = store
    first = build_flow(raw, partition, generated_at="2026-12-08T00:00:00Z")
    second = build_flow(raw, partition, generated_at="2026-12-09T00:00:00Z")
    assert first["generated_at"] != second["generated_at"]
    assert comparable(first) == comparable(second)
    assert encode(first).endswith(b"\n")
