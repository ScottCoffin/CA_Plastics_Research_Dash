from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts import global_shadow_publish as shadow


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_input_digest_is_stable_and_order_independent(tmp_path: Path) -> None:
    paths = tmp_path / "site-data"
    aggregates = tmp_path / "aggregate"
    _write(paths / "global" / "regions.json", b"registry")
    _write(paths / "kenya" / "manifest.json", b"region")
    _write(aggregates / "world" / "manifest.json", b"aggregate")
    first = shadow.input_digest(paths, aggregates)
    assert first == shadow.input_digest(paths, aggregates)
    moved_paths = tmp_path / "other" / "site-data"
    moved_aggregates = tmp_path / "other" / "aggregate"
    for source in sorted(paths.rglob("*")):
        if source.is_file():
            _write(moved_paths / source.relative_to(paths), source.read_bytes())
    for source in sorted(aggregates.rglob("*"), reverse=True):
        if source.is_file():
            _write(moved_aggregates / source.relative_to(aggregates), source.read_bytes())
    assert first == shadow.input_digest(moved_paths, moved_aggregates)


def test_pack_pages_uses_registry_and_tracked_global_allowlist(tmp_path: Path) -> None:
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps(
            {
                "status": "verified",
                "verified_applied_release": True,
                "release_id": "release",
                "namespace": "trial-1-rev",
                "revision_id": "rev",
                "input_digest": "d" * 64,
            }
        ),
        encoding="utf-8",
    )
    candidate = tmp_path / "candidate"
    data = candidate / "site" / "data"
    _write(
        data / "global" / "regions.json",
        json.dumps(
            [
                {"slug": "kenya", "kind": "country", "hostingTier": "pages"},
                {"slug": "costa-rica", "kind": "country", "hostingTier": "r2"},
                {"slug": "california", "kind": "country", "hostingTier": "pages"},
                {"slug": "world", "kind": "scope", "hostingTier": "pages"},
            ]
        ).encode(),
    )
    _write(data / "kenya" / "manifest.json", b"kenya")
    _write(data / "costa-rica" / "manifest.json", b"r2")
    _write(data / "california" / "manifest.json", b"california")
    _write(
        data / "global" / "regions.json",
        json.dumps([{"slug": "kenya", "kind": "country", "hostingTier": "pages"}]).encode(),
    )
    _write(data / "global" / "new-generated.json", b"untracked")

    repo = Path(__file__).parents[1]
    tracked = shadow._tracked_global(repo)
    _write(data / "global" / "new-generated.json", b"untracked")
    with pytest.raises(ValueError, match="Untracked global"):
        shadow.pack_pages(
            candidate,
            tmp_path / "artifact",
            base_sha="abc",
            run_id="1",
            revision_id="rev",
            input_digest_value="d" * 64,
            namespace="trial-1-rev",
            release_id="release",
            publish_report=report,
            repo_root=repo,
        )
    (data / "global" / "new-generated.json").unlink()
    # The registry itself is tracked and the Pages-only region is included.
    assert "site/data/global/regions.json" in tracked
    artifact = tmp_path / "artifact"
    shadow.pack_pages(
        candidate,
        artifact,
        base_sha="abc",
        run_id="1",
        revision_id="rev",
        input_digest_value="d" * 64,
        namespace="trial-1-rev",
        release_id="release",
        publish_report=report,
        repo_root=repo,
    )
    assert (artifact / "site/data/kenya/manifest.json").read_bytes() == b"kenya"
    assert (artifact / "site/data/global/regions.json").is_file()
    assert not (artifact / "site/data/costa-rica").exists()
    assert not (artifact / "site/data/california").exists()
    assert json.loads((artifact / "release_meta.json").read_text()) == {
        "schema": "global-pages-candidate.v1",
        "release_id": "release",
        "namespace": "trial-1-rev",
        "revision_id": "rev",
        "input_digest": "d" * 64,
        "base_sha": "abc",
        "run_id": "1",
        "shadow_release_verified": True,
    }


def _fake_runner(calls: list[list[str]], status: str = "planned", code: int = 0):
    def run(command: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        report = Path(command[command.index("--report-json") + 1])
        report.write_text(
            json.dumps(
                {
                    "status": status,
                    "release_id": "release-1",
                    "puts": {
                        "objects": 2,
                        "manifests": 1,
                        "release_index": 1,
                        "ledger": 1,
                        "head": 1,
                    },
                    "class_a_attempts": 6,
                    "class_b_reads": 4,
                    "live_keys_touched": 0,
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, code, "", "")

    return run


def test_publish_runs_remote_then_apply_with_same_idempotency_inputs(tmp_path: Path) -> None:
    calls: list[list[str]] = []
    report = tmp_path / "report.json"
    summary = tmp_path / "summary.md"
    result = shadow.publish(
        namespace="trial-77-rev-abc",
        run_id="77",
        run_attempt="2",
        revision_id="rev-abc",
        digest="f" * 64,
        apply=True,
        baseline=True,
        aggregate_root=tmp_path / "aggregates",
        report_path=report,
        summary_path=summary,
        runner=_fake_runner(calls),
    )
    assert result == 0
    assert len(calls) == 2
    assert "--remote" in calls[0]
    assert "--apply" not in calls[0]
    assert "--apply" in calls[1] and "--allow-shadow-apply" in calls[1]
    for option in ("--shadow-namespace", "--revision-id", "--input-digest", "--run-id"):
        assert calls[0][calls[0].index(option) + 1] == calls[1][calls[1].index(option) + 1]
    assert "--shadow-baseline" in calls[0] and "--shadow-baseline" in calls[1]
    assert "Class A attempts: 6" in summary.read_text()
    assert "Live keys touched: 0" in summary.read_text()


def test_publish_skips_apply_and_propagates_quota_stop(tmp_path: Path) -> None:
    calls: list[list[str]] = []
    code = shadow.publish(
        namespace="trial-77-rev-abc",
        run_id="77",
        run_attempt="3",
        revision_id="rev-abc",
        digest="f" * 64,
        apply=True,
        baseline=False,
        aggregate_root=tmp_path,
        report_path=tmp_path / "report.json",
        summary_path=tmp_path / "summary.md",
        runner=_fake_runner(calls, status="quota_stop", code=3),
    )
    assert code == 3
    assert len(calls) == 1
    assert "--remote" in calls[0]
    assert "--apply" not in calls[0]


def test_retried_attempt_reuses_namespace_and_idempotency_inputs(tmp_path: Path) -> None:
    calls: list[list[str]] = []
    for attempt in ("1", "2"):
        code = shadow.publish(
            namespace="trial-77-rev-abc",
            run_id="77",
            run_attempt=attempt,
            revision_id="rev-abc",
            digest="f" * 64,
            apply=False,
            baseline=False,
            aggregate_root=tmp_path,
            report_path=tmp_path / f"report-{attempt}.json",
            summary_path=tmp_path / f"summary-{attempt}.md",
            runner=_fake_runner(calls),
        )
        assert code == 0
    assert len(calls) == 2
    for option in ("--shadow-namespace", "--revision-id", "--input-digest", "--run-id"):
        assert calls[0][calls[0].index(option) + 1] == calls[1][calls[1].index(option) + 1]
    assert calls[0][calls[0].index("--run-attempt") + 1] == "1"
    assert calls[1][calls[1].index("--run-attempt") + 1] == "2"


def test_workflow_contract_and_dryrun_remain_publish_free() -> None:
    root = Path(__file__).parents[1]
    workflow = yaml.load(
        (root / ".github/workflows/global_refresh_shadow.yml").read_text(),
        Loader=yaml.BaseLoader,
    )
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert set(workflow["on"]["workflow_dispatch"]["inputs"]) == {
        "mode",
        "apply",
        "baseline",
        "namespace",
    }
    assert workflow["on"]["workflow_dispatch"]["inputs"]["namespace"]["default"] == ""
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"] == {"group": "global-refresh", "cancel-in-progress": "false"}
    job = workflow["jobs"]["publish"]
    assert job["concurrency"] == {"group": "global-publish", "cancel-in-progress": "false"}
    publish_step = next(step for step in job["steps"] if step.get("id") == "shadow")
    assert {key for key in publish_step["env"] if key.startswith("R2_")} == {
        "R2_ACCOUNT_ID",
        "R2_ACCESS_KEY_ID",
        "R2_SECRET_ACCESS_KEY",
        "R2_BUCKET",
    }
    for step in job["steps"]:
        if step.get("id") not in {"shadow", "replay"}:
            assert not any(key.startswith("R2_") for key in step.get("env", {}))
    artifacts = [
        step["with"]["name"]
        for step in job["steps"]
        if step.get("uses", "").startswith("actions/upload-artifact")
    ]
    assert "global-pages-candidate-${{ github.run_id }}" in artifacts
    assert "global-refresh-shadow-${{ github.run_id }}" in artifacts
    package_step = next(step for step in job["steps"] if step.get("id") == "pages")
    assert "--publish-report global_shadow_plan.json" in package_step["run"]
    assert "inputs.apply == true" in package_step["if"]
    assert "steps.replay.outcome == 'success'" in package_step["if"]
    replay = next(step for step in job["steps"] if step.get("id") == "replay")
    assert "global_shadow_replay.json" in replay["run"]
    assert (
        "global_shadow_replay.json"
        in next(
            step
            for step in job["steps"]
            if step.get("uses", "").startswith("actions/upload-artifact")
        )["with"]["path"]
    )

    dryrun_path = root / ".github/workflows/global_refresh_dryrun.yml"
    dryrun = yaml.load(dryrun_path.read_text(), Loader=yaml.BaseLoader)
    assert set(dryrun["on"]) == {"workflow_dispatch"}
    for step in dryrun["jobs"]["dryrun"]["steps"]:
        command = step.get("run", "")
        assert "--apply" not in command
        if "publish" in step.get("name", "").lower():
            assert not any(key.startswith("R2_") for key in step.get("env", {}))


def test_pack_pages_rejects_planned_shadow_release(tmp_path: Path) -> None:
    candidate = tmp_path / "candidate"
    data = candidate / "site/data/global"
    data.mkdir(parents=True)
    (data / "regions.json").write_text('{"regions": []}', encoding="utf-8")
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"status": "planned", "release_id": "release"}), encoding="utf-8")
    with pytest.raises(ValueError, match="verified applied"):
        shadow.pack_pages(
            candidate,
            tmp_path / "artifact",
            base_sha="abc",
            run_id="1",
            revision_id="rev",
            input_digest_value="d" * 64,
            namespace="trial-1-rev",
            release_id="release",
            publish_report=report,
        )


def test_workflow_rejects_baseline_without_full_mode() -> None:
    root = Path(__file__).parents[1]
    workflow = yaml.load(
        (root / ".github/workflows/global_refresh_shadow.yml").read_text(),
        Loader=yaml.BaseLoader,
    )
    first = workflow["jobs"]["publish"]["steps"][0]
    assert first["name"] == "Check inputs"
    assert first["env"] == {
        "MODE": "${{ inputs.mode }}",
        "BASELINE": "${{ inputs.baseline }}",
    }
    assert '[ "$BASELINE" = "true" ] && [ "$MODE" != "full" ]' in first["run"]
    assert "exit 1" in first["run"]


def test_shadow_workflow_shell_variables_are_defined_and_namespace_is_checked() -> None:
    root = Path(__file__).resolve().parents[1]
    workflow = yaml.load(
        (root / ".github/workflows/global_refresh_shadow.yml").read_text(),
        Loader=yaml.BaseLoader,
    )
    for step in workflow["jobs"]["publish"]["steps"]:
        script = step.get("run", "")
        defined = set(step.get("env", {}))
        defined.update(re.findall(r"(?m)^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=", script))
        referenced = set(re.findall(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)", script))
        allowed = {name for name in referenced if name.startswith(("GITHUB_", "RUNNER_"))}
        assert referenced <= defined | allowed, (
            f"{step.get('name')}: {referenced - defined - allowed}"
        )
    scripts = [step.get("run", "") for step in workflow["jobs"]["publish"]["steps"]]
    # Python validation runs after checkout/setup and again before any GITHUB_OUTPUT write.
    assert any("validate_namespace" in script for script in scripts)
    identity = next(
        step for step in workflow["jobs"]["publish"]["steps"] if step.get("id") == "identity"
    )
    assert "REQUESTED_NAMESPACE" in identity["env"]
    assert identity["run"].index("validate_namespace") < identity["run"].index("GITHUB_OUTPUT")
    publish = next(
        step for step in workflow["jobs"]["publish"]["steps"] if step.get("id") == "shadow"
    )
    assert "SHADOW_NAMESPACE_INPUT" not in publish.get("env", {})


def test_full_mode_skips_the_credentialed_harness_publish_plan() -> None:
    root = Path(__file__).parents[1]
    workflow = yaml.load(
        (root / ".github/workflows/global_refresh_shadow.yml").read_text(),
        Loader=yaml.BaseLoader,
    )
    step = next(s for s in workflow["jobs"]["publish"]["steps"] if s.get("id") == "dryrun")
    assert 'if [[ "$MODE" == "full" ]]; then skip=(--skip publish_plan); fi' in step["run"]
    assert '"${skip[@]}"' in step["run"]


def test_workflow_publish_commands_satisfy_the_real_parser(monkeypatch) -> None:
    """The first live replay failed on a missing --summary (run 48915285006)."""
    import shlex

    from scripts import global_shadow_publish as module

    calls = []
    monkeypatch.setattr(module, "publish", lambda **kwargs: calls.append(kwargs) or 0)
    text = Path(".github/workflows/global_refresh_shadow.yml").read_text(encoding="utf-8")
    commands = re.findall(r"args=\((publish [^\n]*)\)\n", text)
    assert len(commands) == 2
    for command in commands:
        assert module.main(shlex.split(command)) == 0
    reports = [call["report_path"] for call in calls]
    summaries = [call["summary_path"] for call in calls]
    assert len(set(reports)) == len(set(summaries)) == 2


def test_pack_pages_accepts_the_relative_root_the_workflow_passes(tmp_path, monkeypatch) -> None:
    """Run 48949961158 failed because "--candidate-root ." met an absolute repo root."""
    repo = tmp_path / "repo"
    rows = [{"slug": "kenya", "kind": "country", "hostingTier": "pages"}]
    _write(repo / "site/data/global/regions.json", json.dumps(rows).encode())
    _write(repo / "site/data/kenya/index.json", b"{}")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    identity = {
        "release_id": "release",
        "namespace": "trial-1-rev",
        "revision_id": "rev",
        "input_digest": "d" * 64,
    }
    report = repo / "plan.json"
    report.write_text(
        json.dumps({"status": "verified", "verified_applied_release": True, **identity}),
        encoding="utf-8",
    )
    monkeypatch.chdir(repo)
    shadow.pack_pages(
        Path("."),
        Path("out"),
        base_sha="abc",
        run_id="1",
        revision_id="rev",
        input_digest_value="d" * 64,
        namespace="trial-1-rev",
        release_id="release",
        publish_report=Path("plan.json"),
        repo_root=repo,
    )
    assert (repo / "out/site/data/kenya/index.json").is_file()
    assert (repo / "out/site/data/global/regions.json").is_file()
