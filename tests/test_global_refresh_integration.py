"""Slice 2 contract boundary: worker 1's partition + tombstones feed worker 2's region selection."""

from __future__ import annotations

import json
from pathlib import Path

from atlas.ingest.global_partition import build_partition
from atlas.ingest.global_raw import _write_page
from atlas.regions.affected import affected_from_files

HEADER = {
    "record_type": "page_header",
    "schema_version": 1,
    "query_version": "test",
    "query_hash": "q" * 64,
    "fetched_utc": "2026-12-02T00:00:00Z",
    "requested_url": "https://api.openalex.org/works?seed",
}


def _work(work_id: str, title: str, countries: list[str]) -> dict:
    return {
        "id": f"https://openalex.org/{work_id}",
        "title": title,
        "publication_year": 2025,
        "publication_date": "2025-04-01",
        "type": "article",
        "language": "en",
        "ids": {"openalex": f"https://openalex.org/{work_id}"},
        "primary_topic": {"id": "https://openalex.org/T1", "display_name": "Plastics"},
        "authorships": [
            {
                "author": {"id": f"https://openalex.org/A{index}{work_id[1:]}"},
                "institutions": [
                    {"id": f"https://openalex.org/I{index}{work_id[1:]}", "country_code": code}
                ],
                "countries": [code],
            }
            for index, code in enumerate(countries, 1)
        ],
        "updated_date": "2026-12-13",
        "is_retracted": False,
        "cited_by_count": 0,
    }


def _tree(root: Path, delta: bool) -> Path:
    pages = root / "data/raw/openalex_global/pages"
    pages.mkdir(parents=True)
    _write_page(
        pages / "2025_00001.jsonl.gz",
        header=HEADER,
        works=[_work("W1", "old W1", ["KE"]), _work("W2", "old W2", ["NO"])],
    )
    _write_page(pages / "2025_00002.jsonl.gz", header=HEADER, works=[_work("W3", "W3", ["IS"])])
    if delta:
        _write_page(
            pages / "zdelta_b20261214T0300Z-00000001_00001.jsonl.gz",
            header={**HEADER, "batch_id": "b20261214T0300Z-00000001"},
            works=[_work("W2", "new W2", ["NO", "KE"]), _work("W4", "W4", ["CR"])],
        )
        refresh = root / "data/interim/global_refresh"
        refresh.mkdir(parents=True)
        (refresh / "tombstones.json").write_text(
            json.dumps(
                {
                    "schema": "global-tombstones.v1",
                    "revision_id": "r20261214T0300Z-00000002",
                    "removed": {
                        "W1": {"reason": "deleted", "alias_of": None},
                        "W3": {"reason": "merged", "alias_of": "W2"},
                    },
                }
            ),
            encoding="utf-8",
        )
    return build_partition(
        root / "data/raw/openalex_global", root / "data/processed/global"
    ).work_regions_path


def test_partition_and_tombstones_feed_affected_region_selection(tmp_path: Path) -> None:
    before = _tree(tmp_path / "before", delta=False)
    after = _tree(tmp_path / "after", delta=True)
    changes = tmp_path / "changes.json"
    changes.write_text(
        json.dumps(
            {
                "schema": "global-changes.v1",
                "revision_id": "r20261214T0300Z-00000002",
                "parent_revision": None,
                "full_rebuild_required": False,
                "reason": None,
                "added": ["W4"],
                "updated": ["W2"],
                "removed": [
                    {"id": "W1", "reason": "deleted", "alias_of": None},
                    {"id": "W3", "reason": "merged", "alias_of": "W2"},
                ],
                "counts": {"added": 1, "updated": 1, "removed": 2},
            }
        ),
        encoding="utf-8",
    )

    result, unknown = affected_from_files(changes, before, after)

    assert unknown == []
    assert result["schema"] == "global-affected.v1"
    assert result["full_rebuild"] is False
    # Kenya loses W1 and gains W2; Norway's W2 changed; Iceland loses its last work (W3 merged
    # into W2, which is not Icelandic); Costa Rica gains W4.
    assert set(result["slugs"]) == {"kenya", "norway", "iceland", "costa-rica"}
    assert "california" not in result["slugs"]
