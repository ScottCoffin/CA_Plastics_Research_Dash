from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "global_pages_handoff.py"
WORKFLOW = (
    Path(__file__).resolve().parents[1] / ".github" / "workflows" / "global_refresh_pages_pr.yml"
)


def run_git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def init_repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git(repo, "init", "-b", "main")
    run_git(repo, "config", "user.name", "Test Owner")
    run_git(repo, "config", "user.email", "owner@example.test")
    (repo / "README.md").write_text("base\n", encoding="utf-8")
    (repo / "site/data/global").mkdir(parents=True)
    (repo / "site/data/global/regions.json").write_text(
        json.dumps(
            {
                "regions": [
                    {"slug": "norway", "kind": "country", "hostingTier": "pages"},
                    {"slug": "california", "kind": "country", "hostingTier": "pages"},
                    {"slug": "france", "kind": "country", "hostingTier": "r2"},
                ]
            }
        ),
        encoding="utf-8",
    )
    (repo / "site/data/global/shared.json").write_text('{"shared":true}\n', encoding="utf-8")
    (repo / "site/data/norway").mkdir(parents=True)
    (repo / "site/data/norway/old.json").write_text('{"old":true}\n', encoding="utf-8")
    run_git(repo, "add", ".")
    run_git(repo, "commit", "-m", "base")
    base = run_git(repo, "rev-parse", "HEAD")
    run_git(repo, "update-ref", "refs/remotes/origin/main", base)
    return repo, base


def make_candidate(tmp_path: Path, base: str, *, paths: dict[str, str] | None = None) -> Path:
    candidate = tmp_path / "candidate"
    (candidate / "site/data/global").mkdir(parents=True)
    (candidate / "site/data/norway").mkdir(parents=True)
    metadata = {
        "schema": "global-pages-candidate.v1",
        "release_id": "trial-release-1",
        "namespace": "trial-1-revision",
        "revision_id": "private-revision",
        "input_digest": "a" * 64,
        "base_sha": base,
        "run_id": "123",
        "shadow_release_verified": True,
    }
    (candidate / "release_meta.json").write_text(json.dumps(metadata), encoding="utf-8")
    defaults = {
        "site/data/global/regions.json": json.dumps(
            {
                "regions": [
                    {"slug": "norway", "kind": "country", "hostingTier": "pages"},
                    {"slug": "california", "kind": "country", "hostingTier": "pages"},
                    {"slug": "france", "kind": "country", "hostingTier": "r2"},
                ]
            }
        ),
        "site/data/global/shared.json": '{"shared":true}\n',
        "site/data/norway/index.json": '{"release":1}\n',
    }
    defaults.update(paths or {})
    for relative, content in defaults.items():
        target = candidate / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return candidate


def invoke(candidate: Path, repo: Path, base: str, *, branch: str = "global-refresh/pages-test"):
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--candidate",
            str(candidate),
            "--repo",
            str(repo),
            "--expected-base",
            base,
            "--branch",
            branch,
        ],
        check=False,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    "extra_path",
    [
        "site/data/california/secret.json",
        "site/data/global/untracked.json",
        "site/other/file.json",
    ],
)
def test_rejects_paths_outside_allowlist(tmp_path: Path, extra_path: str) -> None:
    repo, base = init_repo(tmp_path)
    candidate = make_candidate(tmp_path, base, paths={extra_path: "{}"})
    result = invoke(candidate, repo, base)
    assert result.returncode == 2
    assert "outside the allowlist" in result.stderr


def test_refuses_stale_base_when_candidate_path_changed(tmp_path: Path) -> None:
    repo, base = init_repo(tmp_path)
    candidate = make_candidate(tmp_path, base)
    run_git(repo, "checkout", "-b", "remote-change")
    (repo / "site/data/global/shared.json").write_text('{"shared":false}\n', encoding="utf-8")
    run_git(repo, "commit", "-am", "California or other writer changed shared data")
    moved = run_git(repo, "rev-parse", "HEAD")
    run_git(repo, "update-ref", "refs/remotes/origin/main", moved)
    run_git(repo, "checkout", "--detach", base)
    result = invoke(candidate, repo, base)
    assert result.returncode == 2
    assert "stale base" in result.stderr


def test_rebases_over_unrelated_main_commit(tmp_path: Path) -> None:
    repo, base = init_repo(tmp_path)
    candidate = make_candidate(tmp_path, base)
    run_git(repo, "checkout", "-b", "remote-change")
    (repo / "README.md").write_text("unrelated\n", encoding="utf-8")
    run_git(repo, "commit", "-am", "unrelated documentation")
    moved = run_git(repo, "rev-parse", "HEAD")
    run_git(repo, "update-ref", "refs/remotes/origin/main", moved)
    run_git(repo, "checkout", "--detach", base)
    result = invoke(candidate, repo, base)
    assert result.returncode == 0, result.stderr
    assert "Rebasing candidate" in result.stdout
    assert run_git(repo, "merge-base", "HEAD", moved) == moved
    assert (repo / "README.md").read_text(encoding="utf-8") == "unrelated\n"


def test_refuses_to_overwrite_existing_branch_with_non_bot_commit(tmp_path: Path) -> None:
    repo, base = init_repo(tmp_path)
    candidate = make_candidate(tmp_path, base)
    run_git(repo, "checkout", "-b", "global-refresh/pages-test")
    (repo / "README.md").write_text("human work\n", encoding="utf-8")
    run_git(repo, "commit", "-am", "human change")
    run_git(repo, "checkout", "--detach", base)
    result = invoke(candidate, repo, base)
    assert result.returncode == 2
    assert "non-bot commits" in result.stderr


@pytest.mark.parametrize("slug", [".", "..", "a..b", "bad slug"])
def test_rejects_crafted_pages_slug_before_deletion(tmp_path: Path, slug: str) -> None:
    repo, base = init_repo(tmp_path)
    candidate = make_candidate(tmp_path, base)
    registry = candidate / "site/data/global/regions.json"
    data = json.loads(registry.read_text(encoding="utf-8"))
    data["regions"][0]["slug"] = slug
    registry.write_text(json.dumps(data), encoding="utf-8")
    result = invoke(candidate, repo, base)
    assert result.returncode == 2
    assert "invalid Pages slug" in result.stderr
    assert (repo / "site/data/global/regions.json").is_file()


def test_matching_main_refuses_non_bot_existing_branch(tmp_path: Path) -> None:
    repo, base = init_repo(tmp_path)
    candidate = make_candidate(tmp_path, base)
    # Make the candidate payload identical to main, then leave human work on the PR branch.
    (repo / "site/data/norway/old.json").unlink()
    (repo / "site/data/norway/index.json").write_text('{"release":1}\n', encoding="utf-8")
    run_git(repo, "add", ".")
    run_git(repo, "commit", "-m", "candidate already merged")
    main = run_git(repo, "rev-parse", "HEAD")
    run_git(repo, "update-ref", "refs/remotes/origin/main", main)
    meta = json.loads((candidate / "release_meta.json").read_text(encoding="utf-8"))
    meta["base_sha"] = main
    (candidate / "release_meta.json").write_text(json.dumps(meta), encoding="utf-8")
    run_git(repo, "checkout", "-b", "global-refresh/pages-test")
    (repo / "README.md").write_text("human work\n", encoding="utf-8")
    run_git(repo, "commit", "-am", "human change")
    run_git(repo, "checkout", "--detach", main)
    result = invoke(candidate, repo, main)
    assert result.returncode == 2
    assert "non-bot commits" in result.stderr


def test_matching_main_retains_changed_bot_branch(tmp_path: Path) -> None:
    repo, base = init_repo(tmp_path)
    candidate = make_candidate(tmp_path, base)
    (repo / "site/data/norway/old.json").unlink()
    (repo / "site/data/norway/index.json").write_text('{"release":1}\n', encoding="utf-8")
    run_git(repo, "add", ".")
    run_git(repo, "commit", "-m", "candidate already merged")
    main = run_git(repo, "rev-parse", "HEAD")
    run_git(repo, "update-ref", "refs/remotes/origin/main", main)
    meta = json.loads((candidate / "release_meta.json").read_text(encoding="utf-8"))
    meta["base_sha"] = main
    (candidate / "release_meta.json").write_text(json.dumps(meta), encoding="utf-8")
    run_git(repo, "checkout", "-b", "global-refresh/pages-test")
    (repo / "README.md").write_text("bot work\n", encoding="utf-8")
    run_git(repo, "add", "README.md")
    run_git(
        repo,
        "-c",
        "user.name=github-actions[bot]",
        "-c",
        "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit",
        "-m",
        "bot change",
    )
    branch_sha = run_git(repo, "rev-parse", "HEAD")
    run_git(repo, "checkout", "--detach", main)
    result = invoke(candidate, repo, main)
    assert result.returncode == 0, result.stderr
    assert "retaining existing bot branch" in result.stdout
    assert run_git(repo, "rev-parse", "HEAD") == branch_sha


def test_no_change_exits_zero_when_candidate_matches_main(tmp_path: Path) -> None:
    repo, base = init_repo(tmp_path)
    metadata = {
        "schema": "global-pages-candidate.v1",
        "release_id": "same-release",
        "namespace": "trial-1-revision",
        "revision_id": "private-revision",
        "input_digest": "a" * 64,
        "base_sha": base,
        "run_id": "123",
        "shadow_release_verified": True,
    }
    (repo / "site/data/global/release_meta.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (repo / "site/data/norway/old.json").unlink()
    (repo / "site/data/norway/index.json").write_text('{"release":1}\n', encoding="utf-8")
    run_git(repo, "add", ".")
    run_git(repo, "commit", "-m", "current release metadata")
    base = run_git(repo, "rev-parse", "HEAD")
    run_git(repo, "update-ref", "refs/remotes/origin/main", base)
    candidate = make_candidate(tmp_path, base)
    metadata["base_sha"] = base
    (candidate / "release_meta.json").write_text(json.dumps(metadata), encoding="utf-8")
    (candidate / "site/data/global/release_meta.json").write_text(
        (repo / "site/data/global/release_meta.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    result = invoke(candidate, repo, base)
    assert result.returncode == 0
    assert "no changes" in result.stdout


@pytest.mark.parametrize(
    "mutation",
    [
        {"schema": "wrong"},
        {"drop": "base_sha"},
        {"base_sha": "bad"},
        {"shadow_release_verified": False},
    ],
)
def test_validates_release_metadata(tmp_path: Path, mutation: dict[str, object]) -> None:
    repo, base = init_repo(tmp_path)
    candidate = make_candidate(tmp_path, base)
    meta_path = candidate / "release_meta.json"
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    if "drop" in mutation:
        metadata.pop(mutation["drop"])
    else:
        metadata.update(mutation)
    meta_path.write_text(json.dumps(metadata), encoding="utf-8")
    result = invoke(candidate, repo, base)
    assert result.returncode == 2
    assert "release_meta.json" in result.stderr


def test_workflow_dispatch_permissions_and_concurrency() -> None:
    workflow = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    inputs = workflow["on"]["workflow_dispatch"]["inputs"]
    assert set(inputs) == {"run_id", "release_id"}
    assert workflow["permissions"] == {
        "contents": "write",
        "pull-requests": "write",
        "actions": "read",
    }
    assert workflow["concurrency"] == {
        "group": "global-publish",
        "cancel-in-progress": "false",
    }
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "global-pages-candidate-${{ env.RUN_ID }}" in text
    assert "pull_request" not in workflow["on"]


def test_workflow_keeps_the_candidate_outside_the_checkout() -> None:
    """A candidate inside the checkout is untracked, so the clean-worktree check refuses it."""
    text = Path(".github/workflows/global_refresh_pages_pr.yml").read_text(encoding="utf-8")
    assert "path: ${{ runner.temp }}/candidate" in text
    assert '--candidate "$RUNNER_TEMP/candidate"' in text
    assert "--candidate candidate" not in text
