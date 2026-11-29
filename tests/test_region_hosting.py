"""GP-SCALE-3 tier rule and Git index guard."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from atlas.regions.hosting import BULKY_FILE_LIMIT, PAGES_LIMIT, hosting_tier, measure_payload
from scripts import check_region_git_budget


@pytest.mark.parametrize(
    ("slug", "size", "expected"),
    [
        ("california", (PAGES_LIMIT + 100, PAGES_LIMIT + 1), "pages"),
        ("norway", (PAGES_LIMIT, PAGES_LIMIT), "pages"),
        ("norway", (PAGES_LIMIT + 1, PAGES_LIMIT), "r2"),
        ("norway", (PAGES_LIMIT + 1, PAGES_LIMIT + 1), "r2"),
        ("new-country", (2, 2), "r2"),
    ],
)
def test_tier_rule(slug, size, expected):
    assert hosting_tier(slug, size) == expected


def test_measure_payload_recurses(tmp_path: Path):
    (tmp_path / "authors").mkdir()
    (tmp_path / "authors/a.json").write_bytes(b"123")
    (tmp_path / "index.json").write_bytes(b"12345")
    assert measure_payload(tmp_path) == (8, 5)


def test_git_budget_uses_tracked_blob_sizes_and_keeps_small_files(tmp_path, monkeypatch, capsys):
    if shutil.which("git") is None:
        pytest.skip("Git is required for the index budget check")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")

    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    def write(path, body):
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)

    git("init")
    registry = {
        "schema_version": 1,
        "regions": [
            {
                "slug": "global",
                "name": "Global",
                "tier": "root",
                "parent": None,
                "status": "active",
                "predicate": None,
            },
            *[
                {
                    "slug": slug,
                    "name": slug.title(),
                    "tier": "A",
                    "parent": None,
                    "status": "active",
                    "predicate": {"country_codes": ["NO"]},
                    "site_data_dir": f"site/data/{slug}",
                }
                for slug in ("california", "norway", "r2-country")
            ],
        ],
    }
    write("regions/_registry.yml", json.dumps(registry).encode())
    write("site/data/california/authors/A1.json", b"{}")
    write("site/data/norway/work_text/abstracts.json", b"{}")
    write("site/data/r2-country/small.json", b"0" * BULKY_FILE_LIMIT)
    git("add", "site/data")
    assert check_region_git_budget.main(["--root", str(tmp_path)]) == 0
    report = capsys.readouterr().out
    assert "Git index: 3 files, 1,000,004 uncompressed bytes" in report
    assert "r2-country (r2)" in report
    assert "norway (pages)" in report

    for path in ("authors/A2.json", "institution_works/I1.json", "work_text/abstracts.json"):
        write(f"site/data/r2-country/{path}", b"{}")
    write("site/data/r2-country/index.json", b"x" * (BULKY_FILE_LIMIT + 1))
    git("add", "site/data/r2-country")
    write("site/data/r2-country/index.json", b"{}")
    assert check_region_git_budget.main(["--root", str(tmp_path)]) == 1
    errors = capsys.readouterr().err
    for path in (
        "authors/A2.json",
        "institution_works/I1.json",
        "work_text/abstracts.json",
        "index.json",
    ):
        assert f"site/data/r2-country/{path}" in errors
    assert "small.json" not in errors
