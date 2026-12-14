"""Tests for scripts/git_growth_report.py."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "git_growth_report.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("git_growth_report", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["git_growth_report"] = module
    spec.loader.exec_module(module)
    return module


git_growth_report = _load_module()


def run_git(repo: Path, *args: str, date_iso: str | None = None) -> str:
    """Run git in ``repo`` with fixed user config and optional commit dates."""
    env = os.environ.copy()
    if date_iso is not None:
        env["GIT_AUTHOR_DATE"] = date_iso
        env["GIT_COMMITTER_DATE"] = date_iso
    cmd = [
        "git",
        "-C",
        str(repo),
        "-c",
        "user.name=Test Bot",
        "-c",
        "user.email=bot@example.com",
        *args,
    ]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
    return proc.stdout


def init_repo(tmp_path: Path) -> Path:
    """Create a temporary Git repository."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", str(repo)], capture_output=True, text=True, check=True)
    return repo


def commit_changes(
    repo: Path,
    changes: dict[str, bytes | None],
    message: str,
    date_iso: str,
) -> None:
    """Write or delete files and create a commit at ``date_iso``."""
    for rel_path, content in changes.items():
        target = repo / rel_path
        if content is None:
            run_git(repo, "rm", "-f", rel_path)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            run_git(repo, "add", rel_path)
    run_git(repo, "commit", "-m", message, date_iso=date_iso)


def test_group_of_rules() -> None:
    group_of = git_growth_report.group_of
    assert group_of("site/data/california/polymer/a.json") == "california/polymer"
    assert group_of("site/data/california/index.json") == "california/(files)"
    assert group_of("site/data/global/summary.json") == "global"
    assert group_of("site/data/france/summary.json") == "countries"
    assert group_of("data/processed/clean.parquet") == "data/processed"
    assert group_of("data/interim/tmp.csv") == "data/interim"
    assert group_of("src/app.py") == "code and docs"
    assert group_of("site/data/README.md") == "code and docs"


def test_root_commit_in_window_and_json_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = init_repo(tmp_path)
    commit_changes(
        repo,
        {
            "site/data/california/index.json": b"california root file\n",
            "site/data/global/world.json": b"global data payload\n",
            "README.md": b"hello\n",
        },
        "root commit",
        "2026-12-09T12:00:00Z",
    )

    json_path = tmp_path / "out" / "report.json"
    rc = git_growth_report.main(
        [
            "--repo",
            str(repo),
            "--weeks",
            "2",
            "--until",
            "2026-12-14",
            "--json",
            str(json_path),
        ]
    )
    assert rc == 0

    stdout = capsys.readouterr().out
    assert "2026-W50" in stdout
    assert "2026-W51" in stdout
    assert "all" in stdout
    assert "average per full week:" in stdout
    assert "commits: 1; blobs: 3" in stdout

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["schema"] == "git-growth-v1"
    assert payload["weeks"] == ["2026-W50", "2026-W51"]
    assert payload["commits"] == 1
    assert payload["groups"]["california/(files)"]["2026-W50"]["files"] == 1
    assert payload["groups"]["global"]["2026-W50"]["files"] == 1
    assert payload["groups"]["code and docs"]["2026-W50"]["files"] == 1
    assert payload["groups"]["global"]["2026-W50"]["bytes"] == len(b"global data payload\n")
    assert payload["groups"]["global"]["2026-W50"]["disk_bytes"] > 0


def test_reused_blob_before_window_and_deletion(tmp_path: Path) -> None:
    repo = init_repo(tmp_path)
    preexisting_content = b"identical content from before the window\n"
    deleted_content = b"will be deleted inside window\n"
    reused_in_window = b"new content reused at a second path\n"

    # Commit before the 2-week window ending 2026-12-14 (window starts 2026-12-07).
    commit_changes(
        repo,
        {
            "site/data/global/old.txt": preexisting_content,
            "site/data/france/to_delete.txt": deleted_content,
        },
        "before window",
        "2026-11-10T10:00:00Z",
    )

    # Inside window: reuse preexisting blob, delete a file, add new blob once.
    commit_changes(
        repo,
        {
            "site/data/california/sub/copy_of_old.txt": preexisting_content,
            "site/data/france/to_delete.txt": None,
            "data/processed/first.txt": reused_in_window,
        },
        "window commit 1",
        "2026-12-08T10:00:00Z",
    )

    # Second commit in window reusing the new blob at a second path.
    commit_changes(
        repo,
        {
            "data/interim/second.txt": reused_in_window,
        },
        "window commit 2",
        "2026-12-14T10:00:00Z",
    )

    json_path = tmp_path / "growth.json"
    rc = git_growth_report.main(
        [
            "--repo",
            str(repo),
            "--weeks",
            "2",
            "--until",
            "2026-12-14",
            "--json",
            str(json_path),
        ]
    )
    assert rc == 0

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["commits"] == 2
    assert list(payload["groups"].keys()) == ["data/processed"]
    assert payload["groups"]["data/processed"]["2026-W50"]["files"] == 1
    assert payload["groups"]["data/processed"]["2026-W51"]["files"] == 0


def test_no_full_week_yet(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = init_repo(tmp_path)
    commit_changes(
        repo,
        {"README.md": b"monday commit\n"},
        "monday",
        "2026-12-14T09:00:00Z",
    )

    rc = git_growth_report.main(["--repo", str(repo), "--weeks", "1", "--until", "2026-12-14"])
    assert rc == 0
    stdout = capsys.readouterr().out
    assert "no full week yet" in stdout


def test_bad_revision_exits_with_code_1(tmp_path: Path) -> None:
    repo = init_repo(tmp_path)
    commit_changes(repo, {"README.md": b"init\n"}, "init", "2026-12-14T09:00:00Z")

    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--repo",
            str(repo),
            "--rev",
            "nonexistent-branch",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert proc.stderr.strip() != ""
