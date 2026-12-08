"""Select exported regions touched by a global work change set."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from atlas.regions.atlas import atlas_regions
from atlas.regions.registry import REPO_ROOT, load_registry


def _rows(path: str | Path) -> list[dict[str, Any]]:
    return pq.read_table(path, columns=["work_id", "region_kind", "region_code"]).to_pylist()


def select_affected_regions(
    changes: dict[str, Any],
    before_rows: list[dict[str, Any]],
    after_rows: list[dict[str, Any]],
    *,
    root: Path = REPO_ROOT,
) -> tuple[dict[str, Any], list[str]]:
    """Return the contract output and unknown country codes found in changed membership."""
    change_ids: dict[str, set[str]] = defaultdict(set)
    for work_id in changes.get("added", []):
        change_ids[work_id].add("work_added")
    for work_id in changes.get("updated", []):
        change_ids[work_id].add("work_updated")
    for removed in changes.get("removed", []):
        if not isinstance(removed, dict):
            continue
        work_id = removed.get("id")
        if isinstance(work_id, str):
            change_ids[work_id].add("work_removed")
        alias = removed.get("alias_of")
        if isinstance(alias, str):
            change_ids[alias].add("work_updated")

    registry = load_registry(root / "regions" / "_registry.yml")
    exported = {region.slug for region in atlas_regions(root)} - {"california"}
    code_slugs: dict[str, list[str]] = defaultdict(list)
    for region in registry.regions:
        if region.slug not in exported or region.predicate is None:
            continue
        for code in region.predicate.country_codes:
            code_slugs[code.upper()].append(region.slug)

    memberships: dict[str, set[str]] = defaultdict(set)
    unknown: set[str] = set()
    for row in [*before_rows, *after_rows]:
        if row.get("region_kind") != "country" or row.get("work_id") not in change_ids:
            continue
        code = row.get("region_code")
        if not isinstance(code, str):
            continue
        slugs = code_slugs.get(code.upper(), [])
        if not slugs:
            unknown.add(code)
        memberships[row["work_id"]].update(slugs)

    before_counts: dict[str, int] = defaultdict(int)
    after_counts: dict[str, int] = defaultdict(int)
    for row in before_rows:
        if row.get("region_kind") == "country":
            for slug in code_slugs.get(str(row.get("region_code", "")).upper(), []):
                before_counts[slug] += 1
    for row in after_rows:
        if row.get("region_kind") == "country":
            for slug in code_slugs.get(str(row.get("region_code", "")).upper(), []):
                after_counts[slug] += 1

    reasons: dict[str, set[str]] = defaultdict(set)
    for work_id, slugs in memberships.items():
        kinds = change_ids[work_id]
        for slug in slugs:
            for reason in kinds:
                if reason == "work_removed" and before_counts[slug] > 0 and after_counts[slug] == 0:
                    reasons[slug].add("work_removed_last")
                else:
                    reasons[slug].add(reason)

    is_fallback = bool(changes.get("full_rebuild_required"))
    fallback_reason = changes.get("reason") if is_fallback else None
    output = {
        "schema": "global-affected.v1",
        "revision_id": changes.get("revision_id"),
        "full_rebuild": is_fallback,
        "fallback_reason": fallback_reason,
        "slugs": sorted(exported if is_fallback else reasons),
        "reasons": {slug: sorted(reasons[slug]) for slug in sorted(reasons)}
        if not is_fallback
        else {},
        "shared_steps": ["countries", "scope_overviews", "graphs"],
        "counts": {
            "changed_works": len(change_ids),
            "slugs": len(exported if is_fallback else reasons),
        },
    }
    return output, sorted(unknown)


def affected_from_files(
    changes_path: str | Path,
    before_path: str | Path,
    after_path: str | Path,
    *,
    root: Path = REPO_ROOT,
) -> tuple[dict[str, Any], list[str]]:
    import json

    changes = json.loads(Path(changes_path).read_text(encoding="utf-8"))
    return select_affected_regions(changes, _rows(before_path), _rows(after_path), root=root)
