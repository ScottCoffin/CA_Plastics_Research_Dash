"""Select exported regions touched by a global work change set."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from atlas.build.region_export import MIN_AUTHOR_WORKS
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
    author_regions: dict[str, set[str]] | None = None,
    changed_authors: set[str] | None = None,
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
    for author_id in changed_authors or set():
        for slug in (author_regions or {}).get(author_id, set()) & exported:
            reasons[slug].add("author_metrics")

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
    before_metrics: str | Path | None = None,
    after_metrics: str | Path | None = None,
) -> tuple[dict[str, Any], list[str]]:
    changes = json.loads(Path(changes_path).read_text(encoding="utf-8"))
    changed: set[str] = set()
    regions: dict[str, set[str]] = defaultdict(set)
    if before_metrics and after_metrics:
        old = json.loads(Path(before_metrics).read_text(encoding="utf-8")).get("authors", {})
        new = json.loads(Path(after_metrics).read_text(encoding="utf-8")).get("authors", {})
        changed = {
            author_id
            for author_id, row in new.items()
            if isinstance(row, dict)
            and (
                (author_id not in old and any(value is not None for value in row.values()))
                or (
                    author_id in old
                    and row.get("first_pub_year") != old[author_id].get("first_pub_year")
                )
            )
        }
        if changed:
            partition = root / "data/processed/global"
            work_codes: dict[str, set[str]] = defaultdict(set)
            for row in _rows(after_path):
                if row.get("region_kind") == "country":
                    work_codes[row["work_id"]].add(str(row["region_code"]).upper())
            registry = load_registry(root / "regions" / "_registry.yml")
            code_slugs: dict[str, set[str]] = defaultdict(set)
            for region in registry.regions:
                if region.predicate:
                    for code in region.predicate.country_codes:
                        code_slugs[code.upper()].add(region.slug)
            author_works: dict[tuple[str, str], set[str]] = defaultdict(set)
            for row in pq.read_table(
                partition / "authorships.parquet", columns=["work_id", "author_id"]
            ).to_pylist():
                author_id = row.get("author_id")
                if author_id in changed:
                    for code in work_codes.get(row["work_id"], set()):
                        for slug in code_slugs.get(code, set()):
                            author_works[(author_id, slug)].add(row["work_id"])
            for (author_id, slug), works in author_works.items():
                if len(works) >= MIN_AUTHOR_WORKS:
                    regions[author_id].add(slug)
    return select_affected_regions(
        changes,
        _rows(before_path),
        _rows(after_path),
        root=root,
        author_regions=regions,
        changed_authors=changed,
    )
