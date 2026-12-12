"""Report tracked Git/Pages bytes and reject R2 exports beyond metadata and Worker allowlists."""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections import defaultdict
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.regions.atlas import REGISTRY_RELPATH  # noqa: E402
from atlas.regions.hosting import (  # noqa: E402
    hosting_sizes,
    hosting_tier,
    measure_sizes,
)
from atlas.regions.registry import load_registry  # noqa: E402

PAGES_BUDGET = 1_000_000_000
R2_TRACKED_FILES = frozenset({"region.json", "ambassador_institutions.json"})


def tracked_blob_sizes(root: Path) -> dict[PurePosixPath, int]:
    """Use index blobs so staged files count even if absent or smaller in the worktree."""
    index = subprocess.run(
        ["git", "ls-files", "--stage", "-z"], cwd=root, check=True, capture_output=True
    ).stdout
    paths = {}
    for record in index.split(b"\0"):
        if record:
            header, path = record.split(b"\t", 1)
            mode, oid, stage = header.split()
            if stage != b"0":
                raise ValueError("Resolve unmerged Git entries before checking the budget.")
            if mode != b"160000":
                paths[PurePosixPath(path.decode("utf-8", errors="surrogateescape"))] = oid
    oids = sorted(set(paths.values()))
    sizes = subprocess.run(
        ["git", "cat-file", "--batch-check=%(objectsize)"],
        cwd=root,
        input=b"\n".join(oids) + b"\n" if oids else b"",
        check=True,
        capture_output=True,
    ).stdout.splitlines()
    by_oid = {oid: int(size) for oid, size in zip(oids, sizes, strict=True)}
    return {path: by_oid[oid] for path, oid in paths.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        registry = load_registry(root / REGISTRY_RELPATH)
        recorded = hosting_sizes(root)
        tracked = tracked_blob_sizes(root)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Git budget check failed: {exc}", file=sys.stderr)
        return 1

    folders = {
        PurePosixPath(region.site_data_dir): region.slug
        for region in registry.regions
        if region.site_data_dir is not None and region.tier != "root" and region.status != "retired"
    }
    regional = defaultdict(dict)
    for path, size in tracked.items():
        for parent in path.parents:
            if parent in folders:
                regional[parent][path.relative_to(parent)] = size
                break

    repo_bytes = sum(tracked.values())
    site_bytes = sum(size for path, size in tracked.items() if path.parts[0] == "site")
    print(f"Git index: {len(tracked):,} files, {repo_bytes:,} uncompressed bytes")
    print(f"Tracked site: {site_bytes:,} / {PAGES_BUDGET:,} bytes (Pages site budget)")
    problems = []
    for folder, files in sorted(regional.items()):
        slug = folders[folder]
        size = measure_sizes(files.values())
        tier = hosting_tier(slug, recorded.get(slug, size))
        print(f"{slug} ({tier}): {len(files):,} files, {size[0]:,} bytes, largest {size[1]:,}")
        if tier == "r2":
            problems.extend(
                folder / path
                for path in files
                if path.as_posix() not in R2_TRACKED_FILES and path.parts[0] != "modules"
            )
    for path in sorted(problems)[:25]:
        print(f"Tracked R2 export outside metadata/Worker allowlist: {path}", file=sys.stderr)
    if problems:
        print(f"{len(problems):,} R2 export file(s) are tracked.", file=sys.stderr)
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
