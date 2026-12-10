"""OpenAlex funder acknowledgement extraction from winning active works."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from atlas.ingest.global_partition import WORK_FUNDERS_SCHEMA, _work_funders_table


def test_work_funders_coalesces_award_only_funders_and_bounds_awards(tmp_path: Path) -> None:
    page = tmp_path / "page.jsonl.gz"
    header = {"record_type": "page_header", "fetched_utc": "2026-12-01T00:00:00Z"}
    work = {
        "id": "https://openalex.org/W1",
        "funders": [
            {"id": "https://openalex.org/F1", "display_name": "Funder One"},
            {"id": "https://openalex.org/F1", "display_name": "duplicate"},
        ],
        "awards": [
            {
                "funder_id": "https://openalex.org/F1",
                "funder_display_name": "Award Name",
                "funder_award_id": f" A{i} ",
            }
            for i in range(12)
        ]
        + [
            {
                "funder_id": "https://openalex.org/F2",
                "funder_display_name": "Award Only",
                "funder_award_id": "B1",
            }
        ],
    }
    with gzip.open(page, "wt", encoding="utf-8") as stream:
        stream.write(json.dumps(header) + "\n" + json.dumps(work) + "\n")

    result = _work_funders_table([(header, page)], {"W1": 0}, {})

    assert result.schema.equals(WORK_FUNDERS_SCHEMA, check_metadata=False)
    assert result.to_pylist() == [
        {
            "work_id": "W1",
            "funder_id": "F1",
            "funder_name": "Funder One",
            "award_ids": [f"A{i}" for i in range(10)],
        },
        {"work_id": "W1", "funder_id": "F2", "funder_name": "Award Only", "award_ids": ["B1"]},
    ]
