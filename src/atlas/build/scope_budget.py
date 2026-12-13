"""Measure first-load payload budgets for region scope views."""

from __future__ import annotations

import gzip
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from atlas.regions.scope import DEFAULT_REGION_SLUG

RAW_LIMIT = 2_000_000
# The IA target is 500 KB brotli; gzip level 9, mtime 0, per file, is the stricter stand-in
# because brotli is not a dependency.
GZIP_LIMIT = 500_000
OVERVIEW_RAW_LIMIT = 150_000
SUMMARY_LIMIT = 150_000
VIEWS = ("authors", "institutions")
SCOPE_VIEWS = (*VIEWS, "evidence")
AGGREGATE_VIEWS = ("overview", "network", *SCOPE_VIEWS, "topics")


@dataclass(frozen=True)
class BudgetResult:
    view: str
    raw: int
    gzip: int
    status: Literal["pass", "fail", "legacy"]
    reason: str = ""


def first_data_paths(region_folder: Path, view: str, views_dir: Path | None = None) -> list[Path]:
    """Return the files fetched to show the first data for a scope view."""
    views = views_dir if views_dir is not None else region_folder / "views"
    if view == "overview":
        # The registry lives beside scope folders under views-root, or beside region.json
        # for the conventional site/data layout.
        registry = region_folder.parent / "regions.json"
        return [region_folder / "region.json", registry]
    if view == "network":
        return [views / "network.json"]
    if view == "topics":
        return [
            region_folder / "topics_timeseries.json",
            region_folder / "topic_bursts.json",
        ]
    if view in VIEWS:
        return [
            views / f"{view}_summary.json",
            views / f"{view}_pages/1.json",
            views / f"{view}_index.json",
        ]
    if view == "evidence":
        manifest_path = views / "evidence_manifest.json"
        if manifest_path.is_file():
            json.loads(manifest_path.read_bytes())
            paths = [
                manifest_path,
                views / "evidence_core.json",
                views / "evidence_facet_counts.json",
                views / "evidence_detail/1.json",
            ]
            if (views / "evidence_heatmap.json").is_file():
                paths.append(views / "evidence_heatmap.json")
            return paths
        # Country compatibility format: the core names its immutable bundle folder.
        try:
            version = json.loads((views / "evidence_core.json").read_bytes())["bundleVersion"]
        except (OSError, ValueError, KeyError, TypeError):
            version = "missing"
        return [
            views / f"evidence_bundle/{version}/facets.json",
            views / f"evidence_bundle/{version}/facets.bin",
            views / "evidence_core.json",
            views / "evidence_detail/1.json",
        ]
    raise ValueError(f"Unknown scope view: {view!r}")


def measure(paths: list[Path]) -> tuple[int, int]:
    """Sum raw and independently gzipped bytes for the given files."""
    raw = compressed = 0
    for path in paths:
        body = path.read_bytes()
        raw += len(body)
        compressed += len(gzip.compress(body, compresslevel=9, mtime=0))
    return raw, compressed


def check_region(
    folder: Path,
    slug: str,
    *,
    views_dir: Path | None = None,
    require_evidence: bool = False,
    aggregate: bool = False,
    registry_path: Path | None = None,
) -> list[BudgetResult]:
    """Check first-load budgets for authors, institutions, and evidence."""
    views = views_dir if views_dir is not None else folder / "views"
    results: list[BudgetResult] = []
    aggregate_views = AGGREGATE_VIEWS
    topics_built = any(
        (folder / filename).is_file()
        for filename in ("topics_timeseries.json", "topic_bursts.json")
    )
    if aggregate and registry_path is not None and registry_path.is_file():
        try:
            registry = json.loads(registry_path.read_bytes())
            registry_rows = registry.get("regions", []) if isinstance(registry, dict) else []
            topics_built = topics_built or any(
                isinstance(row, dict)
                and row.get("slug") == slug
                and "topics" in (row.get("views") or [])
                for row in registry_rows
            )
        except (OSError, ValueError, TypeError):
            pass
    if aggregate and not topics_built:
        # Older staged scope fixtures and pre-Topics snapshots have no Topics artifacts or
        # registry route yet. Once activated or built, require and budget both first-load files.
        aggregate_views = tuple(view for view in AGGREGATE_VIEWS if view != "topics")
    for view in aggregate_views if aggregate else SCOPE_VIEWS:
        if view == "evidence" and aggregate and not (views / "evidence_manifest.json").is_file():
            results.append(
                BudgetResult(view, 0, 0, "fail", "missing required evidence_manifest.json")
            )
            continue
        try:
            paths = first_data_paths(folder, view, views)
        except (OSError, ValueError, KeyError, TypeError) as error:
            results.append(BudgetResult(view, 0, 0, "fail", f"invalid opening manifest: {error}"))
            continue
        if view == "overview" and registry_path is not None:
            paths[1] = registry_path
        if view == "evidence" and not (views / "evidence_core.json").is_file():
            if require_evidence and (aggregate or slug != DEFAULT_REGION_SLUG):
                results.append(BudgetResult(view, 0, 0, "fail", "missing evidence_core.json"))
            else:
                results.append(BudgetResult(view, 0, 0, "legacy", "evidence view not built"))
            continue

        missing = [path for path in paths if not path.is_file()]
        if missing:
            names = ", ".join(
                path.relative_to(folder).as_posix()
                if folder in path.parents
                else path.relative_to(views).as_posix()
                if views in path.parents
                else path.as_posix()
                for path in missing
            )
            results.append(BudgetResult(view, 0, 0, "fail", f"missing required files: {names}"))
            continue

        raw, compressed = measure(paths)
        reasons: list[str] = []
        if raw > RAW_LIMIT:
            reasons.append(f"raw {raw:,} exceeds {RAW_LIMIT:,}")
        if compressed > GZIP_LIMIT:
            reasons.append(f"gzip {compressed:,} exceeds {GZIP_LIMIT:,}")
        if view in VIEWS:
            summary_size = paths[0].stat().st_size
            if summary_size > SUMMARY_LIMIT:
                reasons.append(f"summary {summary_size:,} exceeds {SUMMARY_LIMIT:,}")
        if view == "overview" and paths[0].stat().st_size > OVERVIEW_RAW_LIMIT:
            reasons.append(
                f"overview {paths[0].stat().st_size:,} exceeds {OVERVIEW_RAW_LIMIT:,} raw bytes"
            )
        results.append(
            BudgetResult(view, raw, compressed, "fail" if reasons else "pass", "; ".join(reasons))
        )
    if aggregate:
        shared = folder.parent / "shared"
        candidates = sorted(
            (
                path
                for base in (views, shared)
                if base.is_dir()
                for path in base.rglob("*")
                if path.is_file()
            ),
            key=lambda path: path.as_posix(),
        )
        sizes = []
        offenders = []
        for path in candidates:
            raw_size, gzip_size = measure([path])
            sizes.append((raw_size, gzip_size, path))
            if raw_size > RAW_LIMIT or gzip_size > GZIP_LIMIT:
                offenders.append((raw_size, gzip_size, path))
        largest = sorted(
            sizes,
            key=lambda item: (-max(item[0] / RAW_LIMIT, item[1] / GZIP_LIMIT), item[2].as_posix()),
            reverse=False,
        )[:5]
        details = []
        for raw_size, gzip_size, path in sorted(
            offenders,
            key=lambda item: (-max(item[0] / RAW_LIMIT, item[1] / GZIP_LIMIT), item[2].as_posix()),
        )[:5]:
            details.append(
                f"{path.relative_to(folder.parent).as_posix()} "
                f"({raw_size:,} raw, {gzip_size:,} gzip)"
            )
        reason = (
            "oversize files: " + "; ".join(details)
            if offenders
            else "largest files: "
            + "; ".join(
                f"{path.relative_to(folder.parent).as_posix()} "
                f"({raw_size:,} raw, {gzip_size:,} gzip)"
                for raw_size, gzip_size, path in largest
            )
        )
        results.append(
            BudgetResult(
                "on-demand",
                max((raw for raw, _, _ in sizes), default=0),
                max((compressed for _, compressed, _ in sizes), default=0),
                "fail" if offenders else "pass",
                reason,
            )
        )
    return results


def result_dict(slug: str, result: BudgetResult) -> dict[str, object]:
    """Serialize one result for the command line JSON report."""
    return {"slug": slug, **asdict(result)}
