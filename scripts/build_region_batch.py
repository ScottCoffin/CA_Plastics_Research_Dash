"""Build the data and generated pages for one or more registry regions (GP-SCALE-2).

Per region: build_region_export, build_region_pages, build_topics_json, build_network and
build_ambassador_data (offline; domains come from the cache), then build_scope_payloads.
Then build_region_routes and
build_region_profiles once, build_search_index per region (it reads the generated region pages),
build_groups and build_ambassador_regions (offered regions and their eligibility file). Each region
prints its works, total bytes, largest file and KB per work (``--report`` writes them as JSON).
Needs the ignored global partition and raw pages (MEMORY GP-5).

Usage:
    py -3.14 scripts/build_region_batch.py --region norway
    py -3.14 scripts/build_region_batch.py --region norway --region belgium --check
    py -3.14 scripts/build_region_batch.py --region norway --report scratch/regions.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.regions.atlas import atlas_regions  # noqa: E402
from atlas.regions.registry import load_registry  # noqa: E402


def selected_slugs(payload: Any, exported_slugs: list[str]) -> list[str]:
    """Resolve an affected file payload, including full-rebuild fallback."""
    if isinstance(payload, dict) and payload.get("full_rebuild") is True:
        return list(exported_slugs)
    slugs = payload.get("slugs") if isinstance(payload, dict) else payload
    if not isinstance(slugs, list) or not all(isinstance(slug, str) for slug in slugs):
        raise ValueError("regions file must contain a list of slugs")
    return slugs


def write_region_report(path: Path | None, rows: list[dict[str, Any]]) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8", newline="\n")


def measure_region_data(data_dir: Path, slug: str) -> dict[str, Any]:
    """Return work and on-disk byte counts for one region data folder."""
    index = json.loads((data_dir / "index.json").read_text(encoding="utf-8"))
    works = len(index.get("works") or [])
    files = [path for path in data_dir.rglob("*") if path.is_file()]
    total_bytes = sum(path.stat().st_size for path in files)
    largest_file_bytes = max((path.stat().st_size for path in files), default=0)
    return {
        "slug": slug,
        "works": works,
        "total_bytes": total_bytes,
        "largest_file_bytes": largest_file_bytes,
        "kb_per_work": total_bytes / works / 1024 if works else None,
    }


def _run(command: list[str], check: bool) -> bool:
    full_command = [sys.executable, *command]
    if check:
        full_command.append("--check")
    # UTF-8 output: names such as "Sveučilište" or "Đakovo" must print on a Windows console too.
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run(full_command, cwd=ROOT, check=False, env=env)
    if result.returncode:
        print(
            f"ERROR: stopped after failure (exit {result.returncode}): {' '.join(full_command)}",
            file=sys.stderr,
        )
        return False
    return True


def _run_region_steps(
    slug: str, steps: list[list[str]], check: bool
) -> tuple[str, list[tuple[str, str]], tuple[int, str] | None]:
    """Run one region's data steps sequentially, keeping its output together."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    output: list[tuple[str, str]] = []
    for step in steps:
        full_command = [sys.executable, *step]
        if check:
            full_command.append("--check")
        try:
            result = subprocess.run(
                full_command,
                cwd=ROOT,
                check=False,
                env=env,
                text=True,
                capture_output=True,
                encoding="utf-8",
            )
        except OSError as error:
            result = subprocess.CompletedProcess(full_command, 127, "", str(error))
        output.append((result.stdout or "", result.stderr or ""))
        if result.returncode:
            return slug, output, (result.returncode, " ".join(full_command))
    return slug, output, None


def _print_region_output(slug: str, output: list[tuple[str, str]]) -> None:
    if not any(stdout or stderr for stdout, stderr in output):
        return
    print(f"--- {slug} ---")
    for stdout, stderr in output:
        if stdout:
            print(stdout, end="" if stdout.endswith("\n") else "\n")
        if stderr:
            print(stderr, end="" if stderr.endswith("\n") else "\n", file=sys.stderr)


def _run_region_batch(regions: list[Any], check: bool, jobs: int) -> bool:
    """Build per-region data, limiting concurrency and stopping submissions on failure."""
    steps_by_slug = {
        region.slug: [
            ["scripts/build_region_export.py", "--region", region.slug],
            ["scripts/build_region_pages.py", "--slug", region.slug],
            ["scripts/build_topics_json.py", "--region", region.slug],
            ["scripts/build_network.py", "--region", region.slug],
            ["scripts/build_ambassador_data.py", "--slug", region.slug],
            ["scripts/build_scope_payloads.py", "--region", region.slug],
        ]
        for region in regions
    }
    if jobs == 1:
        for region in regions:
            for step in steps_by_slug[region.slug]:
                if not _run(step, check):
                    return False
        return True

    pending_regions = iter(regions)
    failures: list[tuple[int, str]] = []
    with ThreadPoolExecutor(max_workers=jobs) as executor:
        running: dict[Future[tuple[str, list[tuple[str, str]], tuple[int, str] | None]], str] = {}

        def submit_next() -> bool:
            try:
                region = next(pending_regions)
            except StopIteration:
                return False
            future = executor.submit(
                _run_region_steps, region.slug, steps_by_slug[region.slug], check
            )
            running[future] = region.slug
            return True

        for _ in range(min(jobs, len(regions))):
            submit_next()
        while running:
            completed, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in completed:
                running.pop(future)
                slug, output, failure = future.result()
                _print_region_output(slug, output)
                if failure:
                    failures.append(failure)
            if not failures:
                for _ in completed:
                    submit_next()
        if failures:
            code, command = failures[0]
            print(
                f"ERROR: stopped after failure (exit {code}): {command}",
                file=sys.stderr,
            )
            return False
    return True


def main(argv: list[str] | None = None) -> int:
    # Region names (for example Vietnamese place names) do not fit the Windows console code page
    # when output goes to a file; never let a progress line stop the batch.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--region", action="append", help="region slug (repeatable)")
    selection.add_argument(
        "--regions-file",
        type=Path,
        help="affected.json (or JSON list) containing the selected region slugs",
    )
    parser.add_argument("--check", action="store_true", help="check rather than write outputs")
    parser.add_argument("--report", type=Path, help="write the size table as JSON")
    parser.add_argument(
        "--jobs", type=int, default=1, help="regions to build concurrently (default: 1)"
    )
    args = parser.parse_args(argv)
    if args.jobs < 1:
        parser.error("--jobs must be at least 1")

    selected = args.region
    if args.regions_file:
        try:
            payload = json.loads(args.regions_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            print(f"ERROR: cannot read selected regions: {error}", file=sys.stderr)
            return 2
        try:
            selected = selected_slugs(payload, [region.slug for region in atlas_regions()])
        except ValueError as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2

    if args.regions_file and not selected:
        write_region_report(args.report, [])
        print("No affected regions; regional build skipped.")
        return 0

    registry = load_registry()
    regions = []
    for slug in selected:
        try:
            regions.append(registry.get(slug))
        except KeyError:
            print(f"ERROR: unknown region {slug!r}", file=sys.stderr)
            return 2

    # 1. Data per region. index.json from the export is what makes a region an atlas region.
    for offset in range(0, len(regions), 25):
        if not _run_region_batch(regions[offset : offset + 25], args.check, args.jobs):
            return 1
    # 2. Pages: the search index reads the generated region pages (glossary terms), so routes come
    #    first; a new country's search index would otherwise miss them.
    for step in (["scripts/build_region_routes.py"], ["scripts/build_region_profiles.py"]):
        if not _run(step, args.check):
            return 1
    rows = []
    for region in regions:
        slug = region.slug
        if not _run(["scripts/build_search_index.py", "--region", slug], args.check):
            return 1
        try:
            row = measure_region_data(ROOT / (region.site_data_dir or f"site/data/{slug}"), slug)
        except (OSError, json.JSONDecodeError) as error:
            print(f"ERROR: cannot measure {slug}: {error}", file=sys.stderr)
            return 1
        rows.append(row)
        kb_per_work = f"{row['kb_per_work']:.2f}" if row["kb_per_work"] is not None else "n/a"
        print(
            f"{slug}: {row['works']} works, {row['total_bytes']} bytes total, "
            f"{row['largest_file_bytes']} bytes largest, {kb_per_work} KB/work"
        )
    # 3. Global files that list regions (the ambassador eligibility file reads each region's
    #    ambassador_institutions.json, so it follows build_ambassador_data).
    # R2-tier bulky files stay off Git: refresh the ignore list for any new region or file.
    for step in (
        ["scripts/build_groups.py"],
        ["scripts/build_ambassador_regions.py"],
        ["scripts/write_r2_gitignore.py"],
    ):
        if not _run(step, args.check):
            return 1

    if args.report:
        write_region_report(args.report, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
