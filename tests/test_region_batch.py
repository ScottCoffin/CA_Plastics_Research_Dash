"""Tests for regional batch size reporting."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_region_batch", ROOT / "scripts" / "build_region_batch.py"
)
assert SPEC and SPEC.loader
build_region_batch = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_region_batch)


def test_measure_region_data_counts_all_files(tmp_path: Path) -> None:
    index_path = tmp_path / "index.json"
    index_path.write_text(json.dumps({"works": [{}, {}, {}]}), encoding="utf-8")
    nested = tmp_path / "authors"
    nested.mkdir()
    (nested / "one.json").write_bytes(b"12345")
    (nested / "two.json").write_bytes(b"123456789")

    result = build_region_batch.measure_region_data(tmp_path, "sample")
    total = index_path.stat().st_size + 14

    assert result == {
        "slug": "sample",
        "works": 3,
        "total_bytes": total,
        "largest_file_bytes": max(index_path.stat().st_size, 9),
        "kb_per_work": total / 3 / 1024,
    }


def test_default_jobs_keeps_serial_subprocess_path() -> None:
    commands: list[list[str]] = []
    region = SimpleNamespace(slug="norway", site_data_dir="site/data/norway")

    def fake_run(command: list[str], check: bool) -> bool:
        commands.append(command)
        return True

    with (
        patch.object(
            build_region_batch, "load_registry", return_value=SimpleNamespace(get=lambda _: region)
        ),
        patch.object(build_region_batch, "_run", side_effect=fake_run),
        patch.object(
            build_region_batch,
            "measure_region_data",
            return_value={
                "slug": "norway",
                "works": 0,
                "total_bytes": 0,
                "largest_file_bytes": 0,
                "kb_per_work": None,
            },
        ),
    ):
        assert build_region_batch.main(["--region", "norway"]) == 0

    assert commands[:6] == [
        ["scripts/build_region_export.py", "--region", "norway"],
        ["scripts/build_region_pages.py", "--slug", "norway"],
        ["scripts/build_topics_json.py", "--region", "norway"],
        ["scripts/build_network.py", "--region", "norway"],
        ["scripts/build_ambassador_data.py", "--slug", "norway"],
        ["scripts/build_scope_payloads.py", "--region", "norway"],
    ]
    assert len(commands) == 12


def test_parallel_regions_keep_output_blocks_and_fail_fast(
    capsys: pytest.CaptureFixture[str],
) -> None:
    lock = threading.Lock()
    started: list[str] = []
    per_region: dict[str, list[str]] = {slug: [] for slug in ("a", "b", "c")}

    def fake_subprocess(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        slug = (
            command[command.index("--region") + 1]
            if "--region" in command
            else command[command.index("--slug") + 1]
        )
        step = Path(command[1]).name
        with lock:
            started.append(f"{slug}:{step}")
            per_region[slug].append(step)
        time.sleep(0.06 if slug == "a" else 0.12)
        failed = slug == "a"
        return subprocess.CompletedProcess(
            command, 9 if failed else 0, f"{slug}:{step}\n", "bad\n" if failed else ""
        )

    regions = [SimpleNamespace(slug=slug) for slug in ("a", "b", "c")]
    with patch.object(build_region_batch.subprocess, "run", side_effect=fake_subprocess):
        assert build_region_batch._run_region_batch(regions, check=False, jobs=2) is False

    assert [item.split(":", 1)[0] for item in started].count("c") == 0
    assert per_region["a"] == [
        "build_region_export.py",
    ]
    assert len(per_region["b"]) == 6
    output = capsys.readouterr()
    assert output.err.count("ERROR: stopped after failure") == 1
    assert output.out.index("--- a ---") < output.out.index("--- b ---")
    for slug in ("a", "b"):
        lines = [line for line in output.out.splitlines() if line.startswith(f"{slug}:")]
        assert len(lines) == len(per_region[slug])
        assert [line.split(":", 1)[1] for line in lines] == per_region[slug]
