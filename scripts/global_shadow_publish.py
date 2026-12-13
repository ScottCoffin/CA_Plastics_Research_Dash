#!/usr/bin/env python3
"""Digest, package, and publish an isolated global refresh shadow candidate."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from atlas.publish.shadow import validate_namespace

ROOT = Path(__file__).resolve().parents[1]
PUBLISHER = ROOT / "scripts" / "publish_region_r2.py"
PAGES_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    if not root.is_dir():
        raise ValueError(f"Expected a directory: {root}")
    paths = list(root.rglob("*"))
    if any(path.is_symlink() for path in paths):
        raise ValueError(f"Symlink files are not allowed in candidate data: {root}")
    return sorted(path for path in paths if path.is_file())


def input_digest(paths_root: Path, aggregate_root: Path) -> str:
    """Hash all candidate site/data and aggregate bytes with stable POSIX names."""
    entries: list[tuple[str, Path]] = []
    for path in _files(paths_root):
        entries.append((f"site/data/{path.relative_to(paths_root).as_posix()}", path))
    for path in _files(aggregate_root):
        entries.append((f"aggregates/{path.relative_to(aggregate_root).as_posix()}", path))
    digest = hashlib.sha256()
    for name, path in sorted(entries, key=lambda entry: entry[0]):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).hexdigest().encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def _tracked_global(repo: Path) -> set[str]:
    result = subprocess.run(
        ["git", "ls-files", "site/data/global"],  # noqa: S607 - git is supplied by the runner
        cwd=repo,
        check=True,
        text=True,
        capture_output=True,
    )
    return {line.strip().replace("\\", "/") for line in result.stdout.splitlines() if line.strip()}


def pack_pages(
    candidate_root: Path,
    output_root: Path,
    *,
    base_sha: str,
    run_id: str,
    revision_id: str,
    input_digest_value: str,
    namespace: str,
    release_id: str,
    publish_report: Path,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Build the Pages artifact tree from the candidate and Git tracked allowlist."""
    report = _read_report(publish_report)
    if (
        report.get("status") not in {"verified", "noop"}
        or report.get("verified_applied_release") is not True
        or report.get("release_id") != release_id
        or report.get("namespace") != namespace
        or report.get("revision_id") != revision_id
        or report.get("input_digest") != input_digest_value
    ):
        raise ValueError("Pages candidate requires a verified applied shadow release")
    # The workflow passes "--candidate-root .", which relative_to cannot mix with an absolute root.
    candidate_root, repo_root = candidate_root.resolve(), repo_root.resolve()
    data_root = candidate_root / "site" / "data"
    if not data_root.is_dir():
        raise ValueError(f"Candidate site/data is missing: {data_root}")
    registry_path = data_root / "global" / "regions.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    if isinstance(registry, dict):
        rows = registry.get("regions", [])
    elif isinstance(registry, list):
        rows = registry
    else:
        raise ValueError("Candidate region registry has an invalid shape")
    slugs: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Candidate region registry contains a malformed row")
        if row.get("kind") == "country" and row.get("hostingTier") == "pages":
            slug = row.get("slug")
            if slug == "california":
                continue
            if not isinstance(slug, str) or PAGES_SLUG_RE.fullmatch(slug) is None:
                raise ValueError(f"Invalid Pages region slug: {slug!r}")
            slugs.add(slug)
    if "california" in slugs:
        raise ValueError("Pages candidate must not contain a California path")
    tracked = _tracked_global(repo_root)
    global_root = data_root / "global"
    in_checkout = data_root.resolve().is_relative_to((repo_root / "site" / "data").resolve())
    if in_checkout:
        candidate_global = {path.relative_to(repo_root).as_posix() for path in _files(global_root)}
    else:
        # Candidate roots are often staged outside the checkout.
        candidate_global = {
            f"site/data/global/{path.relative_to(global_root).as_posix()}"
            for path in _files(global_root)
        }
    allowed_global = {name for name in tracked if name.startswith("site/data/global/")}
    candidate_names = {
        name if name.startswith("site/data/global/") else f"site/data/global/{name}"
        for name in candidate_global
    }
    untracked = candidate_names - allowed_global
    if untracked:
        raise ValueError(f"Untracked global candidate file: {sorted(untracked)[0]}")

    selected: set[Path] = set()
    for slug in sorted(slugs):
        if not isinstance(slug, str) or PAGES_SLUG_RE.fullmatch(slug) is None:
            raise ValueError(f"Invalid Pages region slug: {slug!r}")
        region_path = data_root / slug
        if region_path.exists():
            selected.update(_files(region_path))
    selected.update(data_root.joinpath(*Path(name).parts[2:]) for name in allowed_global)
    selected = {path for path in selected if path.is_file()}

    if output_root.exists():
        shutil.rmtree(output_root)
    artifact_data = output_root / "site" / "data"
    for source in sorted(selected):
        relative = source.relative_to(data_root)
        if relative.parts and relative.parts[0] == "california":
            raise ValueError("Pages candidate must not contain a California path")
        destination = artifact_data / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    metadata = {
        "schema": "global-pages-candidate.v1",
        "release_id": release_id,
        "namespace": namespace,
        "revision_id": revision_id,
        "input_digest": input_digest_value,
        "base_sha": base_sha,
        "run_id": str(run_id),
        "shadow_release_verified": True,
    }
    output_root.mkdir(parents=True, exist_ok=True)
    (output_root / "release_meta.json").write_text(
        json.dumps(metadata, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    return metadata


def publish(
    *,
    namespace: str,
    run_id: str,
    run_attempt: str,
    revision_id: str,
    digest: str,
    apply: bool,
    baseline: bool,
    aggregate_root: Path,
    report_path: Path,
    summary_path: Path,
    runner: Any = subprocess.run,
) -> int:
    """Run remote planning first, then optional apply using identical inputs."""
    validate_namespace(namespace)
    base = [
        sys.executable,
        str(PUBLISHER),
        "--shadow-namespace",
        namespace,
        "--all",
        "--aggregate-all",
        "--aggregate-root",
        str(aggregate_root),
        "--run-id",
        str(run_id),
        "--run-attempt",
        str(run_attempt),
        "--revision-id",
        revision_id,
        "--input-digest",
        digest,
    ]
    if baseline:
        base.append("--shadow-baseline")
    completed = runner(
        [*base, "--remote", "--report-json", str(report_path)],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    _echo(completed)
    code = int(completed.returncode)
    report = _read_report(report_path)
    status = report.get("status", "failed")
    if apply and code == 0 and status != "quota_stop":
        completed = runner(
            [
                *base,
                "--apply",
                "--allow-shadow-apply",
                "--report-json",
                str(report_path),
            ],
            cwd=ROOT,
            check=False,
            text=True,
            capture_output=True,
        )
        _echo(completed)
        code = int(completed.returncode)
        report = _read_report(report_path)
        status = report.get("status", "failed")
    _write_summary(summary_path, report, code)
    return code


def _echo(completed: Any) -> None:
    """Pass the publisher's own output through (it never prints credentials)."""
    if getattr(completed, "stdout", None):
        sys.stdout.write(completed.stdout)
    if getattr(completed, "stderr", None):
        sys.stderr.write(completed.stderr)


def _read_report(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": "failed", "puts": {}, "live_keys_touched": "unknown"}
    return value if isinstance(value, dict) else {"status": "failed"}


def _write_summary(path: Path, report: dict[str, Any], exit_code: int) -> None:
    puts = report.get("puts", {})
    lines = [
        "## Global shadow publish",
        "",
        f"- Status: **{report.get('status', 'failed')}**",
        f"- Exit status: **{exit_code}**",
        "- PUTs: "
        f"objects {puts.get('objects', 'unknown')}, "
        f"manifests {puts.get('manifests', 'unknown')}, "
        f"release index {puts.get('release_index', 'unknown')}, "
        f"ledger {puts.get('ledger', 'unknown')}, HEAD {puts.get('head', 'unknown')}",
        f"- Class A attempts: {report.get('class_a_attempts', 'unknown')}",
        f"- Class B reads: {report.get('class_b_reads', 'unknown')}",
        f"- Live keys touched: {report.get('live_keys_touched', 'unknown')}",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    digest_parser = sub.add_parser("digest")
    digest_parser.add_argument("--paths-root", type=Path, required=True)
    digest_parser.add_argument("--aggregate-root", type=Path, required=True)
    pack_parser = sub.add_parser("pack-pages")
    for option in ("base-sha", "run-id", "revision-id", "input-digest", "namespace", "release-id"):
        pack_parser.add_argument(f"--{option}", required=True)
    pack_parser.add_argument("--candidate-root", type=Path, required=True)
    pack_parser.add_argument("--out", type=Path, required=True)
    pack_parser.add_argument("--publish-report", type=Path, required=True)
    pub_parser = sub.add_parser("publish")
    pub_parser.add_argument("--namespace", required=True)
    pub_parser.add_argument("--run-id", required=True)
    pub_parser.add_argument("--run-attempt", required=True)
    pub_parser.add_argument("--revision-id", required=True)
    pub_parser.add_argument("--input-digest", required=True)
    pub_parser.add_argument("--aggregate-root", type=Path, required=True)
    pub_parser.add_argument("--report-json", type=Path, required=True)
    pub_parser.add_argument("--summary", type=Path, required=True)
    pub_parser.add_argument("--apply", action="store_true")
    pub_parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "digest":
            print(input_digest(args.paths_root, args.aggregate_root))
            return 0
        if args.command == "pack-pages":
            meta = pack_pages(
                args.candidate_root,
                args.out,
                base_sha=args.base_sha,
                run_id=args.run_id,
                revision_id=args.revision_id,
                input_digest_value=args.input_digest,
                namespace=args.namespace,
                release_id=args.release_id,
                publish_report=args.publish_report,
            )
            print(json.dumps(meta, sort_keys=True))
            return 0
        return publish(
            namespace=args.namespace,
            run_id=args.run_id,
            run_attempt=args.run_attempt,
            revision_id=args.revision_id,
            digest=args.input_digest,
            apply=args.apply,
            baseline=args.baseline,
            aggregate_root=args.aggregate_root,
            report_path=args.report_json,
            summary_path=args.summary,
        )
    except (OSError, ValueError, json.JSONDecodeError, subprocess.CalledProcessError) as error:
        print(f"global shadow publish: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
