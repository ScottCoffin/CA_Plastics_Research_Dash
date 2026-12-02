"""Measure first-load payload budgets for region scope views."""

from __future__ import annotations

import gzip
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from atlas.build.scope_payloads import SUMMARY_LIMIT, VIEWS
from atlas.regions.scope import DEFAULT_REGION_SLUG

RAW_LIMIT = 2_000_000
# The IA target is 500 KB brotli; gzip level 9, mtime 0, per file, is the stricter stand-in
# because brotli is not a dependency.
GZIP_LIMIT = 500_000
SCOPE_VIEWS = (*VIEWS, "evidence")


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
    if view in VIEWS:
        return [
            views / f"{view}_summary.json",
            views / f"{view}_pages/1.json",
            views / f"{view}_index.json",
        ]
    if view == "evidence":
        # The core names its immutable bundle folder; an unreadable core fails as a missing file.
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
) -> list[BudgetResult]:
    """Check first-load budgets for authors, institutions, and evidence."""
    views = views_dir if views_dir is not None else folder / "views"
    results: list[BudgetResult] = []
    for view in SCOPE_VIEWS:
        paths = first_data_paths(folder, view, views)
        if view == "evidence" and not (views / "evidence_core.json").is_file():
            if require_evidence and slug != DEFAULT_REGION_SLUG:
                results.append(BudgetResult(view, 0, 0, "fail", "missing evidence_core.json"))
            else:
                results.append(BudgetResult(view, 0, 0, "legacy", "evidence view not built"))
            continue

        missing = [path for path in paths if not path.is_file()]
        if missing:
            names = ", ".join(
                path.relative_to(folder if folder in path.parents else views).as_posix()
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
        results.append(
            BudgetResult(view, raw, compressed, "fail" if reasons else "pass", "; ".join(reasons))
        )
    return results


def result_dict(slug: str, result: BudgetResult) -> dict[str, object]:
    """Serialize one result for the command line JSON report."""
    return {"slug": slug, **asdict(result)}
