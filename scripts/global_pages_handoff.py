"""Prepare a reviewable Pages data branch from a global refresh artifact."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any

META_SCHEMA = "global-pages-candidate.v1"
META_FIELDS = {
    "schema",
    "release_id",
    "namespace",
    "revision_id",
    "input_digest",
    "base_sha",
    "run_id",
    "shadow_release_verified",
}
NAMESPACE_RE = re.compile(r"^(trial|test)-[0-9]+-[A-Za-z0-9._-]{1,64}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
PAGES_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
BOT_NAMES = {"github-actions[bot]", "GitHub Actions"}
BOT_EMAILS = {"41898282+github-actions[bot]@users.noreply.github.com"}


class HandoffError(Exception):
    """Raised when the candidate or Git state cannot be handed off safely."""


def git(repo: Path, *args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if check and result.returncode:
        raise HandoffError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def _valid_sha(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) in {40, 64}
        and all(char in "0123456789abcdefABCDEF" for char in value)
    )


def read_metadata(candidate: Path, expected_base: str) -> dict[str, Any]:
    path = candidate / "release_meta.json"
    try:
        metadata = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HandoffError(f"invalid candidate release_meta.json: {exc}") from exc
    if not isinstance(metadata, dict) or set(metadata) != META_FIELDS:
        raise HandoffError("release_meta.json has unexpected fields or is missing required fields")
    if metadata["schema"] != META_SCHEMA:
        raise HandoffError(f"release_meta.json schema must be {META_SCHEMA}")
    if metadata["shadow_release_verified"] is not True:
        raise HandoffError("release_meta.json requires a verified applied shadow release")
    for key in ("release_id", "namespace", "revision_id", "input_digest", "run_id"):
        if not isinstance(metadata[key], (str, int)) or not str(metadata[key]).strip():
            raise HandoffError(f"release_meta.json {key} must be a non-empty value")
    if not NAMESPACE_RE.fullmatch(str(metadata["namespace"])):
        raise HandoffError("release_meta.json namespace is invalid")
    if not SHA256_RE.fullmatch(str(metadata["input_digest"])):
        raise HandoffError("release_meta.json input_digest must be a lowercase SHA-256 hex digest")
    if not str(metadata["run_id"]).isdigit():
        raise HandoffError("release_meta.json run_id must be numeric")
    if not _valid_sha(metadata["base_sha"]):
        raise HandoffError("release_meta.json base_sha must be a full Git SHA")
    if metadata["base_sha"].lower() != expected_base.lower():
        raise HandoffError("release_meta.json base_sha does not match --expected-base")
    return metadata


def _pages_slugs(candidate: Path) -> set[str]:
    data_root = candidate / "site" / "data"
    registry_path = data_root / "global" / "regions.json"
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HandoffError(f"invalid candidate site/data/global/regions.json: {exc}") from exc
    regions = registry.get("regions") if isinstance(registry, dict) else None
    if not isinstance(regions, list):
        raise HandoffError("candidate regions.json must contain a regions list")

    pages_slugs: set[str] = set()
    for row in regions:
        if not isinstance(row, dict):
            raise HandoffError("candidate regions.json contains a malformed row")
        slug = row.get("slug")
        if (
            row.get("kind") == "country"
            and row.get("hostingTier") == "pages"
            and slug != "california"
        ):
            if not isinstance(slug, str) or PAGES_SLUG_RE.fullmatch(slug) is None:
                raise HandoffError("candidate regions.json contains an invalid Pages slug")
            pages_slugs.add(slug)
    return pages_slugs


def candidate_allowlist(candidate: Path, repo: Path, expected_base: str) -> set[str]:
    data_root = candidate / "site" / "data"
    pages_slugs = _pages_slugs(candidate)

    tracked = set(
        git(
            repo, "ls-tree", "-r", "--name-only", expected_base, "--", "site/data/global"
        ).splitlines()
    )
    allowed = set(tracked)
    for slug in pages_slugs:
        region = data_root / slug
        if (
            not region.resolve().is_relative_to(data_root.resolve())
            or region.resolve() == data_root.resolve()
        ):
            raise HandoffError("candidate Pages region resolves outside site/data")
        prefix = f"site/data/{slug}/"
        allowed.update(
            path.relative_to(candidate).as_posix() for path in region.rglob("*") if path.is_file()
        )
        if not any(name.startswith(prefix) for name in allowed):
            continue
    # The metadata is written explicitly after copying and is not part of the artifact allowlist.
    missing_global = {path for path in tracked if not (candidate / path).is_file()}
    if missing_global:
        raise HandoffError(
            "candidate is missing tracked global files: " + ", ".join(sorted(missing_global)[:5])
        )
    return allowed


def _check_candidate_paths(candidate: Path, allowed: set[str]) -> None:
    for path in candidate.rglob("*"):
        if path.is_symlink():
            raise HandoffError(f"candidate contains a symlink: {path.relative_to(candidate)}")
        if not path.is_file():
            continue
        relative = path.relative_to(candidate).as_posix()
        if relative == "release_meta.json":
            continue
        if relative not in allowed:
            raise HandoffError(f"candidate contains a path outside the allowlist: {relative}")
        if PurePosixPath(relative).is_absolute() or ".." in PurePosixPath(relative).parts:
            raise HandoffError(f"unsafe candidate path: {relative}")


def _main_sha(repo: Path) -> str:
    value = git(repo, "rev-parse", "--verify", "refs/remotes/origin/main", check=False)
    if not value:
        raise HandoffError("origin/main is unavailable; fetch it before running the handoff")
    return value


def _existing_branch_is_bot_only(repo: Path, branch: str, main_sha: str) -> bool:
    commits = git(repo, "rev-list", branch, "--not", main_sha).splitlines()
    if not commits:
        return True
    for commit in commits:
        name = git(repo, "show", "-s", "--format=%an", commit)
        email = git(repo, "show", "-s", "--format=%ae", commit)
        if name not in BOT_NAMES or email not in BOT_EMAILS:
            return False
    return True


def _changed_paths(repo: Path, base: str, head: str) -> set[str]:
    return set(git(repo, "diff", "--name-only", "-z", base, head).split("\0")) - {""}


def _candidate_matches_main(
    candidate: Path, repo: Path, main_sha: str, allowed: set[str], pages_slugs: set[str]
) -> bool:
    main_files = set(
        git(repo, "ls-tree", "-r", "--name-only", main_sha, "--", "site/data/global").splitlines()
    )
    main_files.discard("site/data/global/release_meta.json")
    for slug in pages_slugs:
        main_files.update(
            git(
                repo, "ls-tree", "-r", "--name-only", main_sha, "--", f"site/data/{slug}"
            ).splitlines()
        )
    candidate_files = {
        path
        for path in allowed
        if path != "site/data/global/release_meta.json" and (candidate / path).is_file()
    }
    if main_files != candidate_files:
        return False
    for relative in sorted(candidate_files):
        result = subprocess.run(
            ["git", "-C", str(repo), "show", f"{main_sha}:{relative}"],
            check=False,
            capture_output=True,
        )
        candidate_bytes = (candidate / relative).read_bytes()
        if result.returncode or result.stdout.replace(b"\r\n", b"\n") != candidate_bytes.replace(
            b"\r\n", b"\n"
        ):
            return False
    return True


def prepare_handoff(
    candidate: Path, repo: Path, expected_base: str, branch: str, dry_run: bool = False
) -> bool:
    """Create/update branch; return True when it contains a commit difference from main."""
    repo = repo.resolve()
    candidate = candidate.resolve()
    expected = git(repo, "rev-parse", "--verify", f"{expected_base}^{{commit}}")
    metadata = read_metadata(candidate, expected)
    if not branch or branch.startswith("-") or any(char.isspace() for char in branch):
        raise HandoffError("branch must be a non-empty Git branch name")
    git(repo, "check-ref-format", "--branch", branch)
    status = git(repo, "status", "--porcelain")
    if status:
        raise HandoffError("repository worktree must be clean")

    allowed = candidate_allowlist(candidate, repo, expected)
    pages_slugs = _pages_slugs(candidate)
    _check_candidate_paths(candidate, allowed)
    main_sha = _main_sha(repo)
    main_paths = _changed_paths(repo, expected, main_sha) if main_sha != expected else set()
    candidate_paths = allowed | {"site/data/global/release_meta.json"}
    if main_paths & candidate_paths:
        overlap = ", ".join(sorted(main_paths & candidate_paths)[:5])
        raise HandoffError(f"stale base: origin/main changed candidate paths: {overlap}")
    if main_sha != expected:
        print(f"Rebasing candidate onto unrelated origin/main changes at {main_sha}")

    branch_exists = (
        subprocess.run(
            ["git", "-C", str(repo), "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
            check=False,
            capture_output=True,
        ).returncode
        == 0
    )
    if branch_exists and not _existing_branch_is_bot_only(repo, branch, main_sha):
        raise HandoffError("existing branch contains non-bot commits; refusing to overwrite it")

    if _candidate_matches_main(candidate, repo, main_sha, allowed, pages_slugs):
        if branch_exists and _changed_paths(repo, main_sha, branch):
            if not dry_run:
                git(repo, "checkout", "--force", branch)
            print("candidate matches main; retaining existing bot branch with changes")
            return True
        print("no changes")
        return False

    # A checkout used by Actions is disposable. The explicit clean-worktree check above prevents
    # this operation from discarding local work in a developer checkout.
    if dry_run:
        print(
            f"Would create {branch} from {main_sha} with {len(allowed)} allowlisted candidate paths"
        )
        return bool(allowed)

    git(repo, "checkout", "--force", "--detach", main_sha)
    git(repo, "checkout", "-B", branch, main_sha)
    target_data = repo / "site" / "data"
    if (
        (repo / "site").is_symlink()
        or target_data.is_symlink()
        or not target_data.resolve().is_relative_to(repo)
    ):
        raise HandoffError("Pages data directory resolves outside the checkout")
    # Remove prior files only inside candidate Pages trees so the bot branch reflects the artifact.
    candidate_pages = pages_slugs
    for slug in candidate_pages:
        target = target_data / slug
        if (
            not target.resolve().is_relative_to(target_data.resolve())
            or target.resolve() == target_data.resolve()
        ):
            raise HandoffError("Pages deletion target resolves outside site/data")
        if target.exists():
            shutil.rmtree(target)

    for relative in sorted(allowed):
        source = candidate / relative
        destination = repo / relative
        if source.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
    meta_target = target_data / "global" / "release_meta.json"
    meta_target.parent.mkdir(parents=True, exist_ok=True)
    meta_target.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    git(repo, "add", "--", *sorted(candidate_paths))
    # Include removals in the allowlisted page trees, without staging unrelated data.
    git(repo, "add", "-u", "--", *(f"site/data/{slug}" for slug in sorted(candidate_pages)))
    staged = git(repo, "diff", "--cached", "--name-only")
    if not staged:
        print("no changes")
        return False
    git(
        repo,
        "-c",
        "user.name=github-actions[bot]",
        "-c",
        "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit",
        "-m",
        f"Global refresh Pages data: {metadata['release_id']}",
    )
    print(f"Prepared {branch}: {len(staged.splitlines())} changed paths")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--expected-base", required=True)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        changed = prepare_handoff(
            args.candidate, args.repo, args.expected_base, args.branch, args.dry_run
        )
        if not changed and not args.dry_run:
            return 0
        return 0
    except HandoffError as exc:
        print(f"handoff refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
