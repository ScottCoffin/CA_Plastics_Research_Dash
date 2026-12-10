"""Compact optional regional payload for OpenAlex funder mentions."""

from __future__ import annotations

from atlas.build.region_export import (
    FUNDING_WORKS_BUDGET_BYTES,
    FUNDING_WORKS_FILE,
    RegionExport,
    _funding_works_payload,
    encode,
)


def test_funding_works_export_is_compact_sorted_and_optional() -> None:
    works = [
        {
            "work_id": "W1",
            "year": 2024,
            "title": "Do not copy title",
            "domain_tags": ["microplastics"],
        },
        {"work_id": "W2", "year": 2025, "title": "Another title", "domain_tags": []},
    ]
    source = [
        {"work_id": "W1", "funder_id": "F2", "funder_name": "Second", "award_ids": ["B"]},
        {"work_id": "W1", "funder_id": "F1", "funder_name": "First", "award_ids": ["A"]},
        {"work_id": "W2", "funder_id": "F1", "funder_name": "First", "award_ids": []},
        {"work_id": "W3", "funder_id": "F0", "funder_name": "Out of scope", "award_ids": []},
    ]

    payload = _funding_works_payload("norway", "2026-12-10T00:00:00Z", works, source)

    assert payload is not None
    assert payload["schema_version"] == "funding-works-v1"
    assert payload["funders"] == [["F1", "First"], ["F2", "Second"]]
    assert payload["works"] == [["W1", 2024, [0, 1], ["A", "B"]], ["W2", 2025, [0], []]]
    assert "title" not in encode(payload).decode()
    assert len(encode(payload)) < FUNDING_WORKS_BUDGET_BYTES
    assert FUNDING_WORKS_FILE in RegionExport("norway", {}, {}, funding_works=payload).files()
    assert FUNDING_WORKS_FILE not in RegionExport("norway", {}, {}).files()
    assert len(encode(payload)) == 291
