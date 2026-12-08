from __future__ import annotations

import pytest

from atlas.regions.affected import select_affected_regions
from scripts import build_region_batch, global_affected_regions


def row(work_id: str, code: str) -> dict[str, str]:
    return {"work_id": work_id, "region_kind": "country", "region_code": code}


def test_selects_added_updated_merge_deleted_multi_country_and_last_work() -> None:
    changes = {
        "schema": "global-changes.v1",
        "revision_id": "r-fixture",
        "full_rebuild_required": False,
        "added": ["W-added"],
        "updated": ["W-updated", "W-canonical"],
        "removed": [
            {"id": "W-alias", "reason": "merged", "alias_of": "W-canonical"},
            {"id": "W-last", "reason": "deleted", "alias_of": None},
        ],
    }
    before = [row("W-updated", "NO"), row("W-alias", "NO"), row("W-last", "NO")]
    after = [
        row("W-added", "KE"),
        row("W-updated", "KE"),
        row("W-canonical", "KE"),
    ]

    result, unknown = select_affected_regions(changes, before, after)

    assert result["revision_id"] == "r-fixture"
    assert result["slugs"] == ["kenya", "norway"]
    assert result["reasons"]["kenya"] == ["work_added", "work_updated"]
    assert result["reasons"]["norway"] == ["work_removed_last", "work_updated"]
    assert result["counts"] == {"changed_works": 5, "slugs": 2}
    assert unknown == []


def test_excludes_california_and_reports_unknown_country_code() -> None:
    changes = {"revision_id": "r-x", "added": ["W1"], "updated": [], "removed": []}
    result, unknown = select_affected_regions(changes, [], [row("W1", "US"), row("W1", "ZZ")])
    assert "california" not in result["slugs"]
    assert unknown == ["ZZ"]


def test_full_rebuild_fallback_selects_all_exported_regions() -> None:
    changes = {
        "revision_id": "r-fallback",
        "full_rebuild_required": True,
        "reason": "missing_prior_state",
        "added": [],
        "updated": [],
        "removed": [],
    }
    result, _ = select_affected_regions(changes, [], [])
    assert result["full_rebuild"] is True
    assert result["fallback_reason"] == "missing_prior_state"
    assert result["slugs"]
    assert "california" not in result["slugs"]


def test_batch_selection_uses_all_slugs_for_fallback_and_empty_for_noop(
    tmp_path,
) -> None:
    exported = ["kenya", "norway"]
    assert (
        build_region_batch.selected_slugs({"full_rebuild": True, "slugs": []}, exported) == exported
    )
    assert build_region_batch.selected_slugs({"full_rebuild": False, "slugs": []}, exported) == []
    report = tmp_path / "regions.json"
    build_region_batch.write_region_report(report, [])
    assert report.read_text(encoding="utf-8") == "[]\n"


def test_save_before_missing_source_has_cold_runner_hint(tmp_path) -> None:
    with pytest.raises(FileNotFoundError, match="restore_parent and partition_before"):
        global_affected_regions.save_before_membership(
            tmp_path / "missing.parquet", tmp_path / "before.parquet"
        )
