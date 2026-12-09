from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from atlas.build.scope_budget import (
    AGGREGATE_VIEWS,
    GZIP_LIMIT,
    RAW_LIMIT,
    check_region,
    first_data_paths,
    measure,
)
from atlas.build.scope_payloads import SUMMARY_LIMIT

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/check_scope_payload_budget.py"


def write_scope(folder: Path, *, evidence: bool = True) -> None:
    views = folder / "views"
    for view in ("authors", "institutions"):
        (views / f"{view}_pages").mkdir(parents=True, exist_ok=True)
        (views / f"{view}_summary.json").write_bytes(b"{}")
        (views / f"{view}_pages/1.json").write_bytes(b"[]")
        (views / f"{view}_index.json").write_bytes(b"{}")
    (folder / "bundle").mkdir(parents=True, exist_ok=True)
    (folder / "bundle/facets.json").write_bytes(b"{}")
    (folder / "bundle/facets.bin").write_bytes(b"\0")
    if evidence:
        (views / "evidence_detail").mkdir(parents=True, exist_ok=True)
        (views / "evidence_core.json").write_bytes(b'{"bundleVersion":"0123456789abcdef"}')
        bundle = views / "evidence_bundle/0123456789abcdef"
        bundle.mkdir(parents=True, exist_ok=True)
        (bundle / "facets.json").write_bytes(b"{}")
        (bundle / "facets.bin").write_bytes(b"\0")
        (views / "evidence_detail/1.json").write_bytes(b"{}")


def run_script(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def test_measure_and_pass(tmp_path: Path) -> None:
    folder = tmp_path / "region"
    write_scope(folder)
    assert measure([folder / "views/authors_summary.json"]) == (2, 22)
    assert all(result.status == "pass" for result in check_region(folder, "region"))


def test_aggregate_topics_first_load_files_are_budgeted(tmp_path: Path) -> None:
    folder = tmp_path / "world"
    folder.mkdir()
    (folder / "topics_timeseries.json").write_bytes(b"{}")
    (folder / "topic_bursts.json").write_bytes(b"{}")
    assert "topics" in AGGREGATE_VIEWS
    assert first_data_paths(folder, "topics") == [
        folder / "topics_timeseries.json",
        folder / "topic_bursts.json",
    ]
    raw, compressed = measure(first_data_paths(folder, "topics"))
    assert raw <= RAW_LIMIT
    assert compressed <= GZIP_LIMIT


def test_raw_budget_fails(tmp_path: Path) -> None:
    folder = tmp_path / "region"
    write_scope(folder)
    (folder / "views/authors_pages/1.json").write_bytes(b"x" * (RAW_LIMIT + 1))
    result = check_region(folder, "region")[0]
    assert result.status == "fail"
    assert "raw" in result.reason


def test_gzip_budget_fails(tmp_path: Path) -> None:
    folder = tmp_path / "region"
    write_scope(folder)
    (folder / "views/authors_pages/1.json").write_bytes(os.urandom(GZIP_LIMIT + 1))
    result = check_region(folder, "region")[0]
    assert result.status == "fail"
    assert "gzip" in result.reason


def test_summary_limit_fails_independently(tmp_path: Path) -> None:
    folder = tmp_path / "region"
    write_scope(folder)
    summary = folder / "views/authors_summary.json"
    summary.write_bytes(b" " * (SUMMARY_LIMIT + 1))
    result = check_region(folder, "region")[0]
    assert result.status == "fail"
    assert "summary" in result.reason


def test_evidence_legacy_required_and_california_exempt(tmp_path: Path) -> None:
    folder = tmp_path / "region"
    write_scope(folder, evidence=False)
    assert check_region(folder, "region")[-1].status == "legacy"
    required = check_region(folder, "region", require_evidence=True)[-1]
    assert required.status == "fail"
    assert "evidence_core.json" in required.reason
    assert check_region(folder, "california", require_evidence=True)[-1].status == "legacy"


def test_missing_required_files_fail_with_reason(tmp_path: Path) -> None:
    results = check_region(tmp_path / "empty", "empty")
    assert all(result.status == "fail" for result in results[:2])
    assert "missing required files" in results[0].reason


def test_committed_selection_and_json_shape(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    folder = tmp_path / "site/data/alpha"
    write_scope(folder)
    subprocess.run(
        ["git", "add", "site/data/alpha/views/authors_summary.json"], cwd=tmp_path, check=True
    )
    report_path = tmp_path / "report.json"
    completed = run_script("--committed", "--root", str(tmp_path), "--json", str(report_path))
    assert completed.returncode == 0, completed.stderr
    assert "alpha authors:" in completed.stdout
    assert "alpha institutions:" in completed.stdout
    assert "alpha evidence:" in completed.stdout
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert isinstance(report, list)
    assert report[0] == {
        "slug": "alpha",
        "view": "authors",
        "raw": 6,
        "gzip": report[0]["gzip"],
        "status": "pass",
        "reason": "",
    }
    assert {item["view"] for item in report} == {"authors", "institutions", "evidence"}


def test_script_exit_codes(tmp_path: Path) -> None:
    folder = tmp_path / "site/data/alpha"
    write_scope(folder)
    passed = run_script("--region", "alpha", "--root", str(tmp_path))
    assert passed.returncode == 0, passed.stderr
    required = run_script("--region", "alpha", "--root", str(tmp_path), "--require-evidence")
    assert required.returncode == 0, required.stderr
    (folder / "views/institutions_pages/1.json").unlink()
    failed = run_script("--region", "alpha", "--root", str(tmp_path))
    assert failed.returncode == 1
