#!/usr/bin/env python3
"""Measure the global restore and build pipeline without publishing any data."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

PHASE_ORDER = (
    "restore_parent",
    "partition_before",
    "save_before",
    "restore",
    "partition",
    "affected",
    "countries",
    "region_pages",
    "california_page",
    "regions",
    "scope_overviews",
    "global_flow",
    "aggregate_views",
    "graphs",
    "works_graph",
    "graph_exports",
    "checks",
    "region_regression",
    "parity",
    "publish_plan",
    "churn",
)
DEFAULT_PHASES = (
    "restore",
    "partition",
    "countries",
    "region_pages",
    "regions",
    "scope_overviews",
    "global_flow",
    "aggregate_views",
    "graphs",
    "works_graph",
    "graph_exports",
    "checks",
    "region_regression",
    "publish_plan",
)
TIME_RE = re.compile(r"Maximum resident set size \(kbytes\):\s*(\d+)")
ELAPSED_RE = re.compile(r"Elapsed \(wall clock\) time \(h:mm:ss or m:ss\):\s*(\S+)")
AGGREGATE_SCOPE_SLUGS = (
    "world",
    "africa",
    "asia",
    "europe",
    "north-america",
    "south-america",
    "oceania",
)


@dataclass(frozen=True)
class Phase:
    name: str
    commands: tuple[tuple[str, ...], ...]
    outputs: tuple[Path, ...]


def parse_time_v(text: str) -> tuple[int | None, float | None]:
    """Extract GNU time -v maximum RSS (KB) and elapsed wall seconds."""
    rss_match = TIME_RE.search(text)
    elapsed_match = ELAPSED_RE.search(text)
    elapsed = parse_elapsed(elapsed_match.group(1)) if elapsed_match else None
    return (int(rss_match.group(1)) if rss_match else None, elapsed)


def parse_elapsed(value: str) -> float | None:
    try:
        parts = [float(part) for part in value.split(":")]
    except ValueError:
        return None
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return None


def _registry_slugs() -> list[str]:
    from atlas.regions.atlas import atlas_regions

    return [region.slug for region in atlas_regions(ROOT) if region.slug != "california"]


def _default_region_jobs() -> int:
    return min(4, os.cpu_count() or 1)


def _save_pages_baseline_command(py: str) -> tuple[str, ...]:
    return (
        py,
        "scripts/check_region_regression.py",
        "--after",
        "site/data",
        "--save-baseline",
        "data/interim/global_refresh/region_baseline",
    )


def _batches(values: Sequence[str], size: int = 25) -> list[tuple[str, ...]]:
    return [tuple(values[index : index + size]) for index in range(0, len(values), size)]


def affected_aggregate_scopes(affected: dict[str, Any]) -> list[str]:
    """World is always rebuilt; add continents represented by affected country slugs."""
    from atlas.regions.continents import continent_for, continent_slug

    countries = set(affected.get("slugs", []))
    if affected.get("full_rebuild"):
        return list(AGGREGATE_SCOPE_SLUGS)
    from atlas.regions.registry import load_registry

    registry = load_registry(ROOT / "regions/_registry.yml")
    codes = [
        code
        for region in registry.regions
        if region.slug in countries and region.predicate is not None
        for code in region.predicate.country_codes
    ]
    continents = {continent_slug(continent_for(code)) for code in codes}
    return ["world", *sorted(continent for continent in continents if continent)]


def _aggregate_views_phase(py: str, mode: str) -> Phase:
    output = Path("data/interim/global_refresh/aggregate")
    global_data = "data/processed/global"
    marker = "@affected-aggregate-scopes@"
    if mode == "full":
        build_views = (
            py,
            "scripts/build_scope_views.py",
            "--global-data",
            global_data,
            "--out",
            str(output),
            "--all",
        )
        build_network = (
            py,
            "scripts/build_network.py",
            "--global-data",
            global_data,
            "--views-root",
            str(output),
            "--all",
        )
        build_overviews = (
            py,
            "scripts/build_scope_overviews.py",
            "--scope",
            "all",
            "--out",
            str(output),
        )
    else:
        build_views = (
            py,
            "scripts/build_scope_views.py",
            "--global-data",
            global_data,
            "--out",
            str(output),
            "--scope",
            marker,
        )
        build_network = (
            py,
            "scripts/build_network.py",
            "--global-data",
            global_data,
            "--views-root",
            str(output),
            "--scope",
            marker,
        )
        build_overviews = (
            py,
            "scripts/build_scope_overviews.py",
            "--scope",
            marker,
            "--out",
            str(output),
        )
    copy_registry = (
        py,
        "-c",
        (
            "from pathlib import Path; import shutil; "
            "src=Path('site/data/global/regions.json'); "
            "dst=Path('data/interim/global_refresh/aggregate/regions.json'); "
            "dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)"
        ),
    )
    # The menus show the World and continent totals from the registry, so it must follow this build.
    refresh_registry = (
        py,
        "scripts/build_region_routes.py",
        "--aggregate-root",
        str(output),
    )
    check = (
        py,
        "scripts/check_scope_payload_budget.py",
        "--views-root",
        str(output),
        "--all",
        "--require-evidence",
    )
    return Phase(
        "aggregate_views",
        (
            build_views,
            (py, "scripts/build_global_author_records.py"),
            build_network,
            build_overviews,
            refresh_registry,
            (py, "scripts/build_region_profiles.py"),
            copy_registry,
            check,
        ),
        (output, Path("data/processed/global/author_records.parquet")),
    )


def build_phase_plan(
    repeat_export: str | None = None,
    mode: str = "full",
    *,
    before_membership_exists: bool | None = None,
    region_jobs: int | None = None,
) -> dict[str, Phase]:
    """Build commands from the checked-in registry and each builder's CLI."""
    py = sys.executable
    region_jobs = _default_region_jobs() if region_jobs is None else region_jobs
    if region_jobs < 1:
        raise ValueError("region_jobs must be at least 1")
    slugs = _registry_slugs()
    if repeat_export and repeat_export not in slugs:
        raise ValueError(
            f"--repeat-export must name a registry export (excluding california): {repeat_export}"
        )
    region_batches = tuple(
        (
            py,
            "scripts/build_region_batch.py",
            "--jobs",
            str(region_jobs),
            *sum((["--region", slug] for slug in batch), []),
        )
        for batch in _batches(slugs)
    )
    checks = (
        (py, "scripts/partition_global.py", "--check"),
        (py, "scripts/build_tier_b.py", "--check"),
        (py, "scripts/build_region_pages.py", "--check"),
        (py, "scripts/build_scope_overviews.py", "--scope", "all", "--site", "--check"),
        (py, "scripts/build_global_graphs.py", "--check"),
        (py, "scripts/build_global_works_graph.py", "--check"),
        (py, "scripts/build_graph_exports.py", "--check"),
    )
    plan = {
        "restore": Phase(
            "restore",
            (
                (
                    py,
                    "scripts/global_store_r2.py",
                    "restore",
                    "--dest",
                    ".",
                    "--revision",
                    "CURRENT",
                    "--or-seed",
                ),
                _save_pages_baseline_command(py),
            ),
            (
                Path("data/raw"),
                Path("data/interim"),
                Path("data/interim/global_refresh/region_baseline"),
            ),
        ),
        "partition": Phase(
            "partition",
            ((py, "scripts/partition_global.py"),),
            (
                Path("data/processed/global"),
                Path("data/processed/global/work_raw_fields.parquet"),
                Path("data/processed/global/work_funders.parquet"),
            ),
        ),
        "countries": Phase(
            "countries",
            ((py, "scripts/build_tier_b.py"),),
            (Path("site/data/global/countries.json"),),
        ),
        "region_pages": Phase(
            "region_pages", ((py, "scripts/build_region_pages.py"),), (Path("site/data"),)
        ),
        "california_page": Phase(
            "california_page",
            ((py, "scripts/build_region_pages.py", "--slug", "california"),),
            (Path("site/data/california"),),
        ),
        "regions": Phase("regions", region_batches, (Path("site/data"),)),
        "region_regression": Phase(
            "region_regression",
            (
                (
                    py,
                    "scripts/check_region_regression.py",
                    "--before",
                    "https://data.plastiverse.live/regions",
                    "--after",
                    "site/data",
                    "--report-json",
                    "data/interim/global_refresh/region_regression.json",
                    "@affected-r2-args@",
                ),
                (
                    py,
                    "scripts/check_region_regression.py",
                    "--before",
                    "data/interim/global_refresh/region_baseline",
                    "--after",
                    "site/data",
                    "--require-baseline",
                    "--report-json",
                    "data/interim/global_refresh/region_regression_pages.json",
                    "@affected-pages-args@",
                ),
            ),
            (
                Path("data/interim/global_refresh/region_regression.json"),
                Path("data/interim/global_refresh/region_regression_pages.json"),
            ),
        ),
        "scope_overviews": Phase(
            "scope_overviews",
            ((py, "scripts/build_scope_overviews.py", "--scope", "all", "--site"),),
            (Path("site/data/global/scopes"),),
        ),
        "global_flow": Phase(
            "global_flow",
            ((py, "scripts/build_global_flow.py"),),
            (Path("site/data/global/flow.json"),),
        ),
        "aggregate_views": _aggregate_views_phase(py, mode),
        "graphs": Phase(
            "graphs", ((py, "scripts/build_global_graphs.py"),), (Path("site/data/global/graphs"),)
        ),
        "works_graph": Phase(
            "works_graph",
            ((py, "scripts/build_global_works_graph.py"),),
            (
                Path("site/data/global/graphs"),
                Path("data/interim/embeddings/global_works_bge_small.npz"),
            ),
        ),
        "graph_exports": Phase(
            "graph_exports",
            ((py, "scripts/build_graph_exports.py"),),
            (Path("site/data/global/graphs"),),
        ),
        "checks": Phase(
            "checks", checks, (Path("site/data/global"), Path("data/processed/global"))
        ),
        "publish_plan": Phase(
            "publish_plan",
            (
                (
                    py,
                    "scripts/publish_region_r2.py",
                    "--all",
                    "--aggregate-all",
                    "--aggregate-root",
                    "data/interim/global_refresh/aggregate",
                    "--remote",
                ),
            ),
            (Path("site/data"),),
        ),
    }
    if mode not in {"full", "delta", "replay"}:
        raise ValueError(f"unknown mode: {mode}")
    if mode in {"delta", "replay"}:
        refresh = Path("data/interim/global_refresh")
        before_membership = refresh / "work_regions_before.parquet"
        plan.update(
            {
                "restore_parent": Phase(
                    "restore_parent",
                    (
                        (
                            py,
                            "scripts/global_store_r2.py",
                            "restore",
                            "--dest",
                            ".",
                            "--revision",
                            "RELEASED",
                        ),
                    ),
                    (Path("data/raw"), refresh),
                ),
                "partition_before": Phase(
                    "partition_before",
                    ((py, "scripts/partition_global.py"),),
                    (
                        Path("data/processed/global"),
                        Path("data/processed/global/work_raw_fields.parquet"),
                        Path("data/processed/global/work_funders.parquet"),
                    ),
                ),
                "save_before": Phase(
                    "save_before",
                    (
                        (
                            py,
                            "scripts/global_affected_regions.py",
                            "--save-before",
                            str(before_membership),
                            "--before-metrics",
                            str(refresh / "region_author_metrics_before.json"),
                        ),
                    ),
                    (before_membership,),
                ),
                "restore": Phase(
                    "restore",
                    (
                        (
                            py,
                            "scripts/global_store_r2.py",
                            "restore",
                            "--dest",
                            ".",
                            "--revision",
                            "CURRENT",
                        ),
                        _save_pages_baseline_command(py),
                    ),
                    (
                        Path("data/raw"),
                        refresh,
                        Path("data/interim/global_refresh/region_baseline"),
                    ),
                ),
                "affected": Phase(
                    "affected",
                    (
                        (
                            py,
                            "scripts/global_affected_regions.py",
                            "--changes",
                            str(refresh / "changes.json"),
                            "--before",
                            str(refresh / "work_regions_before.parquet"),
                            "--after",
                            "data/processed/global/work_regions.parquet",
                            "--before-metrics",
                            str(refresh / "region_author_metrics_before.json"),
                            "--after-metrics",
                            "data/interim/region_author_metrics.json",
                            "--out",
                            str(refresh / "affected.json"),
                        ),
                    ),
                    (refresh / "affected.json",),
                ),
                "regions": Phase(
                    "regions",
                    (
                        (
                            py,
                            "scripts/build_region_batch.py",
                            "--jobs",
                            str(region_jobs),
                            "--regions-file",
                            str(refresh / "affected.json"),
                            "--report",
                            str(refresh / "regions_report.json"),
                        ),
                    ),
                    (Path("site/data"), refresh / "regions_report.json"),
                ),
                "aggregate_views": _aggregate_views_phase(py, mode),
                "parity": Phase(
                    "parity",
                    (
                        (
                            py,
                            "scripts/global_refresh_parity.py",
                            "--before",
                            "data/interim/global_refresh/parity_before",
                            "--after",
                            "site/data",
                            "--out",
                            str(refresh / "parity_report.json"),
                        ),
                    ),
                    (refresh / "parity_report.json",),
                ),
                "publish_plan": Phase(
                    "publish_plan",
                    (
                        (
                            py,
                            "scripts/publish_region_r2.py",
                            "--capture-previous-manifests",
                            str(refresh / "previous_manifests"),
                            "--report-json",
                            str(refresh / "publish_plan.json"),
                            "--region",
                            "@affected-r2-regions@",
                            "--aggregate",
                            "@affected-aggregate-scopes@",
                            "--aggregate-root",
                            "data/interim/global_refresh/aggregate",
                        ),
                    ),
                    (Path("site/data"), refresh / "publish_plan.json"),
                ),
            }
        )
        if before_membership_exists is None:
            before_membership_exists = (ROOT / before_membership).is_file() and (
                ROOT / refresh / "region_author_metrics_before.json"
            ).is_file()
        if before_membership_exists:
            plan.pop("restore_parent")
            plan.pop("partition_before")
            plan.pop("save_before")
    if repeat_export:
        plan["churn"] = Phase(
            "churn",
            ((py, "scripts/build_region_export.py", "--region", repeat_export),),
            (Path(f"site/data/{repeat_export}"),),
        )
    return plan


def parse_phase_selection(
    phases: str | None,
    skip: str | None,
    *,
    repeat_export: str | None = None,
    mode: str = "full",
    before_membership_exists: bool | None = None,
    region_jobs: int | None = None,
) -> list[str]:
    available = build_phase_plan(
        repeat_export,
        mode,
        before_membership_exists=before_membership_exists,
        region_jobs=region_jobs,
    )
    requested = (
        _parse_names(phases, "--phases")
        if phases
        else (
            [
                "restore_parent",
                "partition_before",
                "save_before",
                "restore",
                "partition",
                "affected",
                "countries",
                "california_page",
                "regions",
                "scope_overviews",
                "global_flow",
                "aggregate_views",
                "graphs",
                "works_graph",
                "graph_exports",
                "checks",
                "region_regression",
                "parity",
                "publish_plan",
            ]
            if mode in {"delta", "replay"}
            else list(DEFAULT_PHASES)
        )
    )
    if phases is None:
        requested = [name for name in requested if name in available]
    if phases is None and repeat_export:
        requested.append("churn")
    skipped = set(_parse_names(skip, "--skip")) if skip else set()
    unknown = (set(requested) | skipped) - set(available)
    if unknown:
        raise ValueError(f"unknown phase(s): {', '.join(sorted(unknown))}")
    order = PHASE_ORDER
    if mode in {"delta", "replay"}:
        order = (
            "restore_parent",
            "partition_before",
            "save_before",
            "restore",
            "partition",
            "affected",
            "countries",
            "california_page",
            "regions",
            "scope_overviews",
            "global_flow",
            "aggregate_views",
            "graphs",
            "works_graph",
            "graph_exports",
            "checks",
            "region_regression",
            "parity",
            "publish_plan",
        )
    selected = [name for name in order if name in requested and name not in skipped]
    return selected


def _parse_names(value: str, label: str) -> list[str]:
    names = [name.strip() for name in value.split(",") if name.strip()]
    if not names:
        raise ValueError(f"{label} must contain at least one phase")
    if len(names) != len(set(names)):
        raise ValueError(f"{label} contains duplicate phases")
    return names


def _safe_command(command: Sequence[str]) -> None:
    if any("--apply" in argument for argument in command):
        raise ValueError("refusing to run an argv containing --apply")


def _time_command(command: Sequence[str]) -> tuple[list[str], bool]:
    time_path = Path("/usr/bin/time")
    if time_path.is_file():
        return [str(time_path), "-v", *command], True
    return list(command), False


def _run_subprocess(command: Sequence[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    options = {"check": False, "text": True, "capture_output": True, **kwargs}
    return subprocess.run(command, **options)


def _disk_usage(path: Path) -> dict[str, int]:
    usage = shutil.disk_usage(path)
    return {"total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free}


def _measure_outputs(paths: Sequence[Path]) -> dict[str, Any]:
    total_bytes = 0
    file_count = 0
    measured: dict[str, dict[str, int]] = {}
    counted_files: set[str] = set()
    for path in paths:
        target = ROOT / path
        files = [target] if target.is_file() else list(target.rglob("*")) if target.is_dir() else []
        files = [item for item in files if item.is_file()]
        size = sum(item.stat().st_size for item in files)
        for item in files:
            key = item.resolve().as_posix()
            if key in counted_files:
                continue
            counted_files.add(key)
            total_bytes += item.stat().st_size
            file_count += 1
        measured[path.as_posix()] = {"bytes": size, "files": len(files)}
    return {"bytes": total_bytes, "files": file_count, "paths": measured}


def _file_hashes(paths: Sequence[Path]) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in paths:
        target = ROOT / path
        files = [target] if target.is_file() else list(target.rglob("*")) if target.is_dir() else []
        for item in files:
            if item.is_file():
                hashes[item.relative_to(ROOT).as_posix()] = hashlib.sha256(
                    item.read_bytes()
                ).hexdigest()
    return hashes


def _write_log(
    log_dir: Path,
    phase: str,
    phase_index: int,
    command_index: int,
    command: Sequence[str],
    stdout: str,
    stderr: str,
) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / f"{phase_index:02d}-{phase}-{command_index:02d}.log"
    with path.open("w", encoding="utf-8") as handle:
        handle.write("$ " + " ".join(command) + "\n\n")
        handle.write("[stdout]\n" + stdout + "\n[stderr]\n" + stderr)
    return path


def _planned_puts(output: str) -> int | None:
    matches = re.findall(r"(?:Dry run: )?(\d[\d,]*) PUTs across", output)
    return int(matches[-1].replace(",", "")) if matches else None


def _replay_puts_assertion(report: dict[str, Any]) -> tuple[bool, str | None]:
    """Validate the publisher's structured replay count."""
    try:
        puts = report["totals"]["puts"]
    except (KeyError, TypeError):
        return False, "publish plan report missing or invalid"
    if puts != 0:
        return False, f"expected 0 region PUTs, got {puts}"
    return True, None


def _option_value(command: Sequence[str], option: str) -> str | None:
    try:
        return command[command.index(option) + 1]
    except (ValueError, IndexError):
        return None


def _write_empty_publish_report(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"complete": True, "regions": {}, "totals": {"puts": 0, "bytes": 0}}) + "\n",
        encoding="utf-8",
    )


def run_phase(
    phase: Phase,
    *,
    runner: Callable[..., subprocess.CompletedProcess[str]] = _run_subprocess,
    log_dir: Path,
    phase_index: int,
) -> dict[str, Any]:
    before_disk = _disk_usage(ROOT)
    before_out = _measure_outputs(phase.outputs)
    before_hashes = _file_hashes(phase.outputs) if phase.name == "churn" else {}
    started = time.perf_counter()
    max_rss_kb: int | None = None
    elapsed_from_time: float | None = None
    commands_report: list[dict[str, Any]] = []
    output_chunks: list[str] = []
    log_files: list[str] = []
    return_code = 0
    for command_index, original in enumerate(phase.commands, start=1):
        _safe_command(original)
        wrapped, timed = _time_command(original)
        try:
            completed = runner(wrapped, cwd=ROOT, check=False, text=True, capture_output=True)
        except OSError as error:
            completed = subprocess.CompletedProcess(wrapped, 127, "", str(error))
        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
        rss, elapsed = parse_time_v(stderr)
        if rss is not None:
            max_rss_kb = max(max_rss_kb or 0, rss)
        if elapsed is not None:
            elapsed_from_time = (elapsed_from_time or 0) + elapsed
        _write_log(
            log_dir,
            phase.name,
            phase_index,
            command_index,
            original,
            stdout,
            stderr,
        )
        log_files.append(f"{phase_index:02d}-{phase.name}-{command_index:02d}.log")
        output_chunks.extend((stdout, stderr))
        command_status = int(completed.returncode)
        commands_report.append(
            {"argv": list(original), "exit_code": command_status, "timed": timed}
        )
        if command_status:
            return_code = command_status
            break
    duration = time.perf_counter() - started
    after_disk = _disk_usage(ROOT)
    after_out = _measure_outputs(phase.outputs)
    after_hashes = _file_hashes(phase.outputs) if phase.name == "churn" else {}
    combined_output = "\n".join(output_chunks)
    return {
        "name": phase.name,
        "exit_code": return_code,
        "seconds": round(elapsed_from_time if elapsed_from_time is not None else duration, 3),
        "max_rss_kb": max_rss_kb,
        "disk": {"before": before_disk, "after": after_disk},
        "output": {"before": before_out, "after": after_out},
        "churn": {
            "changed_files": sum(
                before_hashes.get(path) != after_hashes.get(path)
                for path in before_hashes.keys() | after_hashes.keys()
            )
        }
        if phase.name == "churn"
        else None,
        "commands": commands_report,
        "planned_puts": _planned_puts(combined_output) if phase.name == "publish_plan" else None,
        "log_files": log_files,
    }


def execute(
    selected: Sequence[str],
    *,
    report_path: Path,
    log_dir: Path,
    runner: Callable[..., subprocess.CompletedProcess[str]] = _run_subprocess,
    phase_plan: dict[str, Phase] | None = None,
    mode: str = "full",
) -> dict[str, Any]:
    plan = phase_plan or build_phase_plan()
    results: list[dict[str, Any]] = []
    for index, name in enumerate(selected, start=1):
        phase = plan[name]
        parity_skipped = False
        if name == "region_regression":
            from atlas.regions.atlas import atlas_regions

            regions = atlas_regions(ROOT)
            pages = [
                r.slug for r in regions if r.hosting_tier == "pages" and r.slug != "california"
            ]
            slugs = [r.slug for r in regions if r.hosting_tier == "r2" and r.slug != "california"]
            if mode in {"delta", "replay"}:
                try:
                    affected = json.loads(
                        (ROOT / "data/interim/global_refresh/affected.json").read_text(
                            encoding="utf-8"
                        )
                    )
                    if (
                        not isinstance(affected, dict)
                        or not isinstance(affected.get("slugs"), list)
                        or any(not isinstance(slug, str) for slug in affected["slugs"])
                    ):
                        raise ValueError(
                            "affected.json must be an object with a list of string slugs"
                        )
                    changed = set(affected["slugs"])
                    if affected.get("full_rebuild"):
                        changed = {*slugs, *pages}
                    slugs = [slug for slug in slugs if slug in changed]
                    pages = [slug for slug in pages if slug in changed]
                except (OSError, ValueError, TypeError) as exc:
                    phase = Phase(
                        phase.name,
                        ((sys.executable, "-c", f"raise SystemExit({str(exc)!r})"),),
                        phase.outputs,
                    )
                    slugs, pages = [], []
            expanded = []
            for command in phase.commands:
                target_slugs = slugs if "@affected-r2-args@" in command else pages
                if "@affected-r2-args@" not in command and "@affected-pages-args@" not in command:
                    expanded.append(command)
                    continue
                marker = (
                    "@affected-r2-args@"
                    if "@affected-r2-args@" in command
                    else "@affected-pages-args@"
                )
                command = tuple(part for part in command if part != marker)
                if marker == "@affected-pages-args@" or marker == "@affected-r2-args@":
                    command = (
                        *command,
                        *(arg for slug in target_slugs for arg in ("--region", slug)),
                    )
                if not target_slugs:
                    continue
                expanded.append(command)
            phase = Phase(phase.name, tuple(expanded), phase.outputs)
        if name == "aggregate_views" and mode in {"delta", "replay"}:
            affected_path = ROOT / "data/interim/global_refresh/affected.json"
            try:
                affected = json.loads(affected_path.read_text(encoding="utf-8"))
                scopes = affected_aggregate_scopes(affected)
            except (OSError, ValueError, TypeError):
                scopes = list(AGGREGATE_SCOPE_SLUGS)
            aggregate_root = ROOT / "data/interim/global_refresh/aggregate"
            if any(
                not (aggregate_root / scope / "membership.json").is_file()
                for scope in AGGREGATE_SCOPE_SLUGS
            ):
                scopes = list(AGGREGATE_SCOPE_SLUGS)
            scopes_record = ROOT / "data/interim/global_refresh/aggregate_scopes.json"
            scopes_record.parent.mkdir(parents=True, exist_ok=True)
            scopes_record.write_text(
                json.dumps({"scopes": scopes}, sort_keys=True) + "\n", encoding="utf-8"
            )
            commands = []
            for command in phase.commands:
                if "@affected-aggregate-scopes@" not in command:
                    commands.append(command)
                    continue
                option = "--scope"
                marker_index = command.index("@affected-aggregate-scopes@")
                expanded = list(command[: marker_index - 1])
                for scope in scopes:
                    expanded.extend((option, scope))
                expanded.extend(command[marker_index + 1 :])
                commands.append(tuple(expanded))
            phase = Phase(phase.name, tuple(commands), phase.outputs)
        if name == "publish_plan" and mode in {"delta", "replay"}:
            affected_path = ROOT / "data/interim/global_refresh/affected.json"
            try:
                affected = json.loads(affected_path.read_text(encoding="utf-8"))
                from atlas.regions.atlas import atlas_regions

                regions = atlas_regions(ROOT)
                requested_slugs = affected.get("slugs", [])
                if affected.get("full_rebuild"):
                    requested_slugs = [region.slug for region in regions]
                r2 = {
                    region.slug
                    for region in regions
                    if region.hosting_tier == "r2" and region.slug != "california"
                }
                slugs = [slug for slug in requested_slugs if slug in r2]
            except (OSError, ValueError, TypeError):
                slugs = []
                affected = {}
            try:
                if any(row["name"] == "aggregate_views" for row in results):
                    scopes_record = ROOT / "data/interim/global_refresh/aggregate_scopes.json"
                    aggregate_scopes = json.loads(scopes_record.read_text(encoding="utf-8")).get(
                        "scopes", []
                    )
                else:
                    aggregate_scopes = affected_aggregate_scopes(affected)
                if not aggregate_scopes:
                    aggregate_scopes = ["world"]
            except (OSError, ValueError, TypeError):
                aggregate_scopes = ["world"]
            commands = []
            for command in phase.commands:
                resolved: list[str] = []
                index = 0
                while index < len(command):
                    argument = command[index]
                    if (
                        argument == "--region"
                        and index + 1 < len(command)
                        and command[index + 1] == "@affected-r2-regions@"
                    ):
                        for slug in slugs:
                            resolved.extend(("--region", slug))
                        index += 2
                    elif (
                        argument == "--aggregate"
                        and index + 1 < len(command)
                        and command[index + 1] == "@affected-aggregate-scopes@"
                    ):
                        for slug in aggregate_scopes:
                            resolved.extend(("--aggregate", slug))
                        index += 2
                    else:
                        resolved.append(argument)
                        index += 1
                commands.append(tuple(resolved))
            has_targets = bool(slugs or aggregate_scopes)
            phase = Phase(phase.name, tuple(commands) if has_targets else (), phase.outputs)
            if not has_targets:
                publish_report_path = ROOT / "data/interim/global_refresh/publish_plan.json"
                _write_empty_publish_report(publish_report_path)
        if name == "parity" and phase.commands:
            before_arg = _option_value(phase.commands[0], "--before")
            if before_arg and not (ROOT / before_arg).exists():
                report_arg = _option_value(phase.commands[0], "--out")
                parity_report_path = ROOT / report_arg if report_arg else None
                if parity_report_path:
                    parity_report_path.parent.mkdir(parents=True, exist_ok=True)
                    parity_report_path.write_text(
                        json.dumps({"skipped": "no reference"}, indent=2) + "\n",
                        encoding="utf-8",
                    )
                phase = Phase(phase.name, (), phase.outputs)
                parity_skipped = True
        result = run_phase(phase, runner=runner, log_dir=log_dir, phase_index=index)
        if parity_skipped:
            result["skipped"] = "no reference"
        if name == "publish_plan" and mode == "replay" and not result["exit_code"]:
            report_file = ROOT / "data/interim/global_refresh/publish_plan.json"
            try:
                publish_report = json.loads(report_file.read_text(encoding="utf-8"))
                valid, reason = _replay_puts_assertion(publish_report)
                if not valid:
                    result["exit_code"] = 1
                    result["replay_assertion"] = reason
            except (OSError, ValueError, KeyError, TypeError):
                result["exit_code"] = 1
                result["replay_assertion"] = "publish plan report missing or invalid"
        results.append(result)
        if result["exit_code"]:
            break
    total_seconds = round(sum(phase["seconds"] for phase in results), 3)
    report = {
        "schema": "global-dryrun.v1",
        "commit": _git_commit(),
        "runner": {
            "os": os.name,
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "github_runner_os": os.environ.get("RUNNER_OS"),
            "github_runner_arch": os.environ.get("RUNNER_ARCH"),
            "github_run_id": os.environ.get("GITHUB_RUN_ID"),
            "recorded_at_utc": datetime.now(UTC).isoformat(),
        },
        "selected_phases": list(selected),
        "phases": results,
        "totals": {
            "seconds": total_seconds,
            "max_rss_kb": max((phase["max_rss_kb"] or 0 for phase in results), default=0) or None,
            "output_bytes": sum(phase["output"]["after"]["bytes"] for phase in results),
            "output_files": sum(phase["output"]["after"]["files"] for phase in results),
            "planned_puts": next(
                (phase["planned_puts"] for phase in results if phase["planned_puts"] is not None),
                None,
            ),
        },
        "skipped_checks": [
            {
                "check": "check_region_links.py",
                "reason": "requires an assembled Framework site; not built in this dry-run harness",
            }
        ],
        "exit_code": next((phase["exit_code"] for phase in results if phase["exit_code"]), 0),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, text=True, capture_output=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phases", help="comma-separated phase names")
    parser.add_argument("--skip", help="comma-separated phase names to skip")
    parser.add_argument("--report", type=Path, default=Path("dryrun_report.json"))
    parser.add_argument("--mode", choices=("full", "delta", "replay"), default="full")
    parser.add_argument(
        "--region-jobs",
        type=int,
        default=_default_region_jobs(),
        help="regions to build concurrently (default: min(4, CPU count))",
    )
    parser.add_argument(
        "--repeat-export", metavar="SLUG", help="rerun one region export and measure byte churn"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="print the command plan without running it"
    )
    args = parser.parse_args(argv)
    try:
        phase_plan = build_phase_plan(args.repeat_export, args.mode, region_jobs=args.region_jobs)
        selected = parse_phase_selection(
            args.phases,
            args.skip,
            repeat_export=args.repeat_export,
            mode=args.mode,
            region_jobs=args.region_jobs,
        )
    except (ValueError, OSError) as error:
        parser.error(str(error))
    if args.dry_run:
        print(
            json.dumps(
                {
                    name: [list(command) for command in phase_plan[name].commands]
                    for name in selected
                },
                indent=2,
            )
        )
        return 0
    report = execute(
        selected,
        report_path=args.report,
        log_dir=Path("dryrun_logs"),
        phase_plan=phase_plan,
        mode=args.mode,
    )
    print(f"Dry run finished with exit code {report['exit_code']}; report: {args.report}")
    return int(report["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
