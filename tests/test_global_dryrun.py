from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from scripts import global_dryrun as dryrun


@pytest.fixture
def tiny_plan() -> dict[str, dryrun.Phase]:
    return {
        "first": dryrun.Phase("first", (("python", "first.py"),), (Path("missing-first"),)),
        "second": dryrun.Phase("second", (("python", "second.py"),), (Path("missing-second"),)),
    }


def test_default_and_explicit_phase_plan() -> None:
    with patch.object(dryrun, "_registry_slugs", return_value=["norway", "belgium"]):
        assert dryrun.parse_phase_selection(None, None) == list(dryrun.DEFAULT_PHASES)
        assert dryrun.parse_phase_selection("graphs,partition", None) == ["partition", "graphs"]
        assert dryrun.parse_phase_selection("graphs,partition", "graphs") == ["partition"]
        assert dryrun.parse_phase_selection(None, None, repeat_export="norway")[-1] == "churn"
        plan = dryrun.build_phase_plan()
    assert len(plan["regions"].commands) == 1
    assert "--region" in plan["regions"].commands[0]
    assert "--jobs" in plan["regions"].commands[0]
    assert plan["regions"].commands[0][plan["regions"].commands[0].index("--jobs") + 1] == str(
        dryrun._default_region_jobs()
    )
    assert "california" not in plan["regions"].commands[0]


def test_region_batches_are_capped_at_25() -> None:
    slugs = [f"region-{index}" for index in range(26)]
    with patch.object(dryrun, "_registry_slugs", return_value=slugs):
        commands = dryrun.build_phase_plan()["regions"].commands
    assert len(commands) == 2
    assert commands[0].count("--region") == 25
    assert commands[1].count("--region") == 1


def test_full_default_selection_stays_unchanged_and_delta_builds_california() -> None:
    expected_full = [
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
    ]
    with patch.object(dryrun, "_registry_slugs", return_value=["norway"]):
        selected_full = dryrun.parse_phase_selection(None, None)
        delta_plan = dryrun.build_phase_plan(mode="delta")

    assert selected_full == expected_full
    assert "california_page" not in selected_full
    assert delta_plan["california_page"].commands == (
        (dryrun.sys.executable, "scripts/build_region_pages.py", "--slug", "california"),
    )
    assert delta_plan["california_page"].outputs == (Path("site/data/california"),)
    assert all("--apply" not in command for command in delta_plan["california_page"].commands)


def test_delta_and_replay_plans_are_selected_and_safe() -> None:
    with patch.object(dryrun, "_registry_slugs", return_value=["norway", "belgium"]):
        plan = dryrun.build_phase_plan(mode="delta")
        selected = dryrun.parse_phase_selection(
            None, None, mode="delta", before_membership_exists=False
        )
    assert selected == [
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
    assert "RELEASED" in plan["restore_parent"].commands[0]
    assert plan["partition_before"].commands[0][-1] == "scripts/partition_global.py"
    side_table = Path("data/processed/global/work_raw_fields.parquet")
    assert side_table in plan["partition_before"].outputs
    assert side_table in plan["partition"].outputs
    assert "--revision" in plan["restore"].commands[0]
    assert "CURRENT" in plan["restore"].commands[0]
    assert any("work_regions_before.parquet" in part for part in plan["save_before"].commands[0])
    assert "--regions-file" in plan["regions"].commands[0]
    assert plan["regions"].commands[0][1:4] == (
        "scripts/build_region_batch.py",
        "--jobs",
        str(dryrun._default_region_jobs()),
    )
    assert "--capture-previous-manifests" in plan["publish_plan"].commands[0]
    assert all(
        "--apply" not in " ".join(command) for phase in plan.values() for command in phase.commands
    )
    replay = dryrun.build_phase_plan(mode="replay", before_membership_exists=False)
    assert replay["restore"].commands == plan["restore"].commands
    assert "@affected-aggregate-scopes@" in plan["aggregate_views"].commands[0]
    assert "--require-evidence" in plan["aggregate_views"].commands[-1]


def test_region_regression_order_and_skip_in_every_mode() -> None:
    with patch.object(dryrun, "_registry_slugs", return_value=["norway"]):
        for mode in ("full", "delta", "replay"):
            selected = dryrun.parse_phase_selection(
                None, None, mode=mode, before_membership_exists=True
            )
            assert selected.index("regions") < selected.index("region_regression")
            assert selected.index("checks") < selected.index("region_regression")
            skipped = dryrun.parse_phase_selection(
                None, "region_regression", mode=mode, before_membership_exists=True
            )
            assert "region_regression" not in skipped
        full = dryrun.build_phase_plan()
        delta = dryrun.build_phase_plan(mode="delta", before_membership_exists=True)
    assert "region_baseline" in " ".join(full["restore"].commands[-1])
    assert "region_baseline" in " ".join(delta["restore"].commands[-1])


def test_delta_region_regression_only_targets_rebuilt_regions(tmp_path: Path) -> None:
    affected_path = tmp_path / "data/interim/global_refresh/affected.json"
    affected_path.parent.mkdir(parents=True)
    affected_path.write_text(json.dumps({"slugs": ["norway"]}), encoding="utf-8")
    plan = {
        "region_regression": dryrun.Phase(
            "region_regression",
            (
                (
                    "python",
                    "check.py",
                    "--before",
                    "https://data.plastiverse.live/regions",
                    "@affected-r2-args@",
                ),
                ("python", "check.py", "--before", "baseline", "@affected-pages-args@"),
            ),
            (),
        )
    }
    seen: list[list[str]] = []

    def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(command)
        return subprocess.CompletedProcess(command, 0, "PASS\n", "")

    class Region:
        def __init__(self, slug: str, tier: str):
            self.slug = slug
            self.hosting_tier = tier

    with (
        patch.object(dryrun, "ROOT", tmp_path),
        patch(
            "atlas.regions.atlas.atlas_regions",
            return_value=[Region("norway", "r2"), Region("france", "pages")],
        ),
    ):
        report = dryrun.execute(
            ["region_regression"],
            report_path=tmp_path / "report.json",
            log_dir=tmp_path / "logs",
            runner=fake_runner,
            phase_plan=plan,
            mode="delta",
        )
    assert report["exit_code"] == 0
    assert len(seen) == 1
    assert seen[0][-2:] == ["--region", "norway"]


@pytest.mark.parametrize("content", [None, "{", "[]", '{"slugs": [1]}', '{"slugs": null}'])
def test_delta_region_regression_fails_closed_for_invalid_affected(tmp_path: Path, content) -> None:
    affected_path = tmp_path / "data/interim/global_refresh/affected.json"
    affected_path.parent.mkdir(parents=True)
    if content is not None:
        affected_path.write_text(content, encoding="utf-8")
    plan = {
        "region_regression": dryrun.Phase(
            "region_regression", (("python", "unused", "@affected-r2-args@"),), ()
        )
    }

    class Region:
        slug = "norway"
        hosting_tier = "r2"

    with (
        patch.object(dryrun, "ROOT", tmp_path),
        patch("atlas.regions.atlas.atlas_regions", return_value=[Region()]),
    ):
        report = dryrun.execute(
            ["region_regression"],
            report_path=tmp_path / "report.json",
            log_dir=tmp_path / "logs",
            phase_plan=plan,
            mode="delta",
        )
    assert report["exit_code"] != 0


def test_delta_region_regression_empty_affected_is_valid_skip(tmp_path: Path) -> None:
    affected_path = tmp_path / "data/interim/global_refresh/affected.json"
    affected_path.parent.mkdir(parents=True)
    affected_path.write_text('{"slugs": []}', encoding="utf-8")
    plan = {
        "region_regression": dryrun.Phase(
            "region_regression", (("python", "unused", "@affected-r2-args@"),), ()
        )
    }

    class Region:
        slug = "norway"
        hosting_tier = "r2"

    with (
        patch.object(dryrun, "ROOT", tmp_path),
        patch("atlas.regions.atlas.atlas_regions", return_value=[Region()]),
    ):
        report = dryrun.execute(
            ["region_regression"],
            report_path=tmp_path / "report.json",
            log_dir=tmp_path / "logs",
            phase_plan=plan,
            mode="delta",
        )
    assert report["exit_code"] == 0


def test_aggregate_phase_in_every_mode_and_affected_continents() -> None:
    with patch.object(dryrun, "_registry_slugs", return_value=["norway", "kenya"]):
        for mode in ("full", "delta", "replay"):
            plan = dryrun.build_phase_plan(mode=mode)
            selected = dryrun.parse_phase_selection(
                None, None, mode=mode, before_membership_exists=True
            )
            assert "aggregate_views" in plan
            assert "aggregate_views" in selected
            assert selected.index("aggregate_views") > selected.index("scope_overviews")
            assert plan["global_flow"].outputs == (Path("site/data/global/flow.json"),)
            assert selected.index("scope_overviews") < selected.index("global_flow")
            aggregate_scripts = [command[1] for command in plan["aggregate_views"].commands]
            assert aggregate_scripts.index(
                "scripts/build_global_author_records.py"
            ) < aggregate_scripts.index("scripts/build_network.py")
            # The menu counts follow the new aggregates, before the registry is copied for upload.
            registry = aggregate_scripts.index("scripts/build_region_routes.py")
            assert aggregate_scripts.index("scripts/build_scope_overviews.py") < registry
            assert aggregate_scripts[registry + 1] == "scripts/build_region_profiles.py"
            assert aggregate_scripts[registry + 2] == "-c"
            assert (
                Path("data/processed/global/author_records.parquet")
                in plan["aggregate_views"].outputs
            )
    assert dryrun.affected_aggregate_scopes({"slugs": ["norway", "kenya"]}) == [
        "world",
        "africa",
        "europe",
    ]
    assert dryrun.affected_aggregate_scopes({"slugs": [], "full_rebuild": False}) == ["world"]


def test_region_jobs_override_applies_to_full_and_regions_file() -> None:
    with patch.object(dryrun, "_registry_slugs", return_value=["norway"]):
        full = dryrun.build_phase_plan(region_jobs=2)
        delta = dryrun.build_phase_plan(mode="delta", region_jobs=3)
    assert full["regions"].commands[0][1:4] == (
        "scripts/build_region_batch.py",
        "--jobs",
        "2",
    )
    assert delta["regions"].commands[0][1:4] == (
        "scripts/build_region_batch.py",
        "--jobs",
        "3",
    )
    with pytest.raises(ValueError, match="region_jobs"):
        dryrun.build_phase_plan(region_jobs=0)


def test_warm_runner_skips_parent_restore_and_partition() -> None:
    with patch.object(dryrun, "_registry_slugs", return_value=["norway"]):
        plan = dryrun.build_phase_plan(mode="delta", before_membership_exists=True)
        selected = dryrun.parse_phase_selection(
            None, None, mode="delta", before_membership_exists=True
        )
    assert not {"restore_parent", "partition_before", "save_before"} & plan.keys()
    assert selected[:4] == ["restore", "partition", "affected", "countries"]


def test_full_restore_uses_current_with_seed_fallback() -> None:
    with patch.object(dryrun, "_registry_slugs", return_value=["norway"]):
        command = dryrun.build_phase_plan(mode="full")["restore"].commands[0]
    assert command[-3:] == ("--revision", "CURRENT", "--or-seed")


def test_parity_skips_and_records_when_reference_is_absent(tmp_path: Path) -> None:
    plan = {
        "parity": dryrun.Phase(
            "parity",
            (
                (
                    "python",
                    "scripts/global_refresh_parity.py",
                    "--before",
                    "missing",
                    "--after",
                    "site",
                    "--out",
                    "parity.json",
                ),
            ),
            (Path("parity.json"),),
        )
    }

    def should_not_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise AssertionError("parity subprocess should be skipped without a reference")

    with patch.object(dryrun, "ROOT", tmp_path):
        report = dryrun.execute(
            ["parity"],
            report_path=tmp_path / "dryrun.json",
            log_dir=tmp_path / "logs",
            runner=should_not_run,
            phase_plan=plan,
        )
    assert report["phases"][0]["skipped"] == "no reference"
    assert json.loads((tmp_path / "parity.json").read_text()) == {"skipped": "no reference"}
    assert (tmp_path / "dryrun.json").is_file()


def test_empty_publish_report_is_zero_puts(tmp_path: Path) -> None:
    path = tmp_path / "publish.json"
    dryrun._write_empty_publish_report(path)
    assert json.loads(path.read_text())["totals"]["puts"] == 0


def test_replay_zero_put_assertion_uses_structured_report() -> None:
    assert dryrun._replay_puts_assertion({"totals": {"puts": 0}}) == (True, None)
    assert dryrun._replay_puts_assertion({"totals": {"puts": 1}}) == (
        False,
        "expected 0 region PUTs, got 1",
    )
    assert not dryrun._replay_puts_assertion({"complete": False})[0]


def test_replay_publish_plan_includes_aggregate_and_reports_zero_puts(tmp_path: Path) -> None:
    phase = dryrun.Phase(
        "publish_plan",
        (
            (
                "python",
                "publisher.py",
                "--region",
                "@affected-r2-regions@",
                "--aggregate",
                "@affected-aggregate-scopes@",
            ),
        ),
        (Path("site/data"), Path("data/interim/global_refresh/publish_plan.json")),
    )

    def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        report_path = tmp_path / "data/interim/global_refresh/publish_plan.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps({"complete": True, "totals": {"puts": 0}}))
        return subprocess.CompletedProcess(command, 0, "Dry run: 0 PUTs across 2 regions.\n", "")

    with patch.object(dryrun, "ROOT", tmp_path):
        report = dryrun.execute(
            ["publish_plan"],
            report_path=tmp_path / "dryrun.json",
            log_dir=tmp_path / "logs",
            runner=fake_runner,
            phase_plan={"publish_plan": phase},
            mode="replay",
        )
    result = report["phases"][0]
    assert report["exit_code"] == 0
    assert result["planned_puts"] == 0
    assert "--aggregate" in result["commands"][0]["argv"]
    assert "world" in result["commands"][0]["argv"]


def test_delta_aggregate_expansion_keeps_arguments_after_marker(tmp_path: Path) -> None:
    affected = tmp_path / "data/interim/global_refresh/affected.json"
    affected.parent.mkdir(parents=True, exist_ok=True)
    affected.write_text(json.dumps({"slugs": ["norway"]}), encoding="utf-8")
    for scope in dryrun.AGGREGATE_SCOPE_SLUGS:
        member = tmp_path / "data/interim/global_refresh/aggregate" / scope / "membership.json"
        member.parent.mkdir(parents=True, exist_ok=True)
        member.write_text("{}", encoding="utf-8")
    phase = dryrun.build_phase_plan(mode="delta")["aggregate_views"]
    seen: list[list[str]] = []

    def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(list(command))
        return subprocess.CompletedProcess(command, 0, "PASS\n", "")

    with patch.object(dryrun, "ROOT", tmp_path):
        report = dryrun.execute(
            ["aggregate_views"],
            report_path=tmp_path / "dryrun.json",
            log_dir=tmp_path / "logs",
            runner=fake_runner,
            phase_plan={"aggregate_views": phase},
            mode="delta",
        )
    assert report["exit_code"] == 0
    argv = [
        command for command in seen if any("build_scope_overviews.py" in part for part in command)
    ]
    assert argv, seen
    overviews = argv[0]
    assert "@affected-aggregate-scopes@" not in overviews
    assert overviews[-2] == "--out"
    assert Path(overviews[-1]) == Path("data/interim/global_refresh/aggregate")
    assert ["--scope", "world"] == overviews[
        overviews.index("--scope") : overviews.index("--scope") + 2
    ]
    assert ["--scope", "europe"] == overviews[
        overviews.index("europe") - 1 : overviews.index("europe") + 1
    ]


def test_apply_refusal() -> None:
    with pytest.raises(ValueError, match="--apply"):
        dryrun._safe_command(["python", "publisher.py", "--apply"])


def test_time_v_parsing() -> None:
    sample = """\
Command being timed: "python build.py"
Elapsed (wall clock) time (h:mm:ss or m:ss): 1:02.50
Maximum resident set size (kbytes): 123456
"""
    assert dryrun.parse_time_v(sample) == (123456, 62.5)


def test_report_schema_with_fake_runner(tmp_path: Path, tiny_plan: dict[str, dryrun.Phase]) -> None:
    def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 0, "PASS\n", "")

    report = dryrun.execute(
        ["first"],
        report_path=tmp_path / "report.json",
        log_dir=tmp_path / "logs",
        runner=fake_runner,
        phase_plan=tiny_plan,
    )
    saved = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["schema"] == "global-dryrun.v1"
    assert saved["schema"] == "global-dryrun.v1"
    assert saved["phases"][0]["commands"][0]["exit_code"] == 0
    assert saved["phases"][0]["disk"]["before"]["free_bytes"] >= 0
    assert saved["totals"]["seconds"] >= 0
    assert (tmp_path / "logs" / "01-first-01.log").is_file()


def test_default_runner_runs_a_real_command(tmp_path: Path) -> None:
    # Hosted run 46882594773 failed: run_phase passes check/text/capture_output and the
    # default runner passed them again. Exercise the real subprocess path, not a fake.
    import sys

    plan = {"echo": dryrun.Phase("echo", ((sys.executable, "-c", "print('ok')"),), ())}
    with patch.object(dryrun, "_safe_command", lambda command: None):
        report = dryrun.execute(
            ["echo"],
            report_path=tmp_path / "report.json",
            log_dir=tmp_path / "logs",
            phase_plan=plan,
        )
    assert report["exit_code"] == 0
    assert "ok" in (tmp_path / "logs" / "01-echo-01.log").read_text(encoding="utf-8")


def test_output_measure_deduplicates_file_inside_reported_directory(tmp_path: Path) -> None:
    folder = tmp_path / "data"
    folder.mkdir()
    side_table = folder / "side.parquet"
    side_table.write_bytes(b"side")
    (folder / "other.parquet").write_bytes(b"other")
    with patch.object(dryrun, "ROOT", tmp_path):
        measured = dryrun._measure_outputs((Path("data"), Path("data/side.parquet")))
    assert measured["bytes"] == len(b"sideother")
    assert measured["files"] == 2
    assert measured["paths"]["data"]["bytes"] == len(b"sideother")
    assert measured["paths"]["data/side.parquet"]["bytes"] == len(b"side")


def test_stops_at_first_failure(tmp_path: Path, tiny_plan: dict[str, dryrun.Phase]) -> None:
    seen: list[list[str]] = []

    def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(command)
        code = 7 if "first.py" in command else 0
        return subprocess.CompletedProcess(command, code, "", "failed" if code else "")

    report = dryrun.execute(
        ["first", "second"],
        report_path=tmp_path / "report.json",
        log_dir=tmp_path / "logs",
        runner=fake_runner,
        phase_plan=tiny_plan,
    )
    assert len(seen) == 1
    assert report["exit_code"] == 7
    assert [phase["name"] for phase in report["phases"]] == ["first"]


def test_workflow_is_dispatch_only_and_read_only() -> None:
    workflow_path = Path(__file__).parents[1] / ".github/workflows/global_refresh_dryrun.yml"
    raw = workflow_path.read_text(encoding="utf-8")
    workflow = yaml.load(raw, Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert workflow["on"]["workflow_dispatch"]["inputs"]["mode"]["default"] == "full"
    assert workflow["permissions"] == {"contents": "read"}
    assert "--apply" not in raw
    assert "OPENALEX_API_KEY" not in raw
    assert "OPENALEX_API_KEY_ALT" not in raw
    assert "actions/checkout@v7" in raw
    assert "actions/upload-artifact@v" in raw


def test_full_rebuild_region_regression_covers_both_tiers(tmp_path: Path) -> None:
    affected_path = tmp_path / "data/interim/global_refresh/affected.json"
    affected_path.parent.mkdir(parents=True)
    affected_path.write_text(json.dumps({"slugs": [], "full_rebuild": True}), encoding="utf-8")
    with patch.object(dryrun, "_registry_slugs", return_value=["norway"]):
        phase = dryrun.build_phase_plan()["region_regression"]
    seen: list[list[str]] = []

    def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(command)
        return subprocess.CompletedProcess(command, 0, "PASS\n", "")

    class Region:
        def __init__(self, slug: str, tier: str):
            self.slug = slug
            self.hosting_tier = tier

    with (
        patch.object(dryrun, "ROOT", tmp_path),
        patch(
            "atlas.regions.atlas.atlas_regions",
            return_value=[Region("france", "r2"), Region("norway", "pages")],
        ),
    ):
        dryrun.execute(
            ["region_regression"],
            report_path=tmp_path / "report.json",
            log_dir=tmp_path / "logs",
            runner=fake_runner,
            phase_plan={"region_regression": phase},
            mode="delta",
        )
    assert [command[-1] for command in seen] == ["france", "norway"]


def test_save_baseline_never_replaces_a_data_directory(tmp_path: Path) -> None:
    from scripts import check_region_regression as check

    refresh = tmp_path / "data/interim/global_refresh"
    keep = tmp_path / "data/interim/keep.txt"
    refresh.mkdir(parents=True)
    keep.write_text("x", encoding="utf-8")
    with patch.object(check, "ROOT", tmp_path):
        for target in (refresh, refresh.parent, tmp_path):
            with pytest.raises(ValueError, match="refusing"):
                check.save_baseline(target)
    assert keep.is_file()
