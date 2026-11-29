"""Tests for scripts/check_region_links.py (GP-10b): static link check of regional pages."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "check_region_links", ROOT / "scripts" / "check_region_links.py"
)
assert SPEC is not None and SPEC.loader is not None
checker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checker)


def write(path: Path, text: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_site(tmp_path: Path, index_body: str) -> Path:
    site = tmp_path / "site"
    write(site / "norway" / "index.html", f"<html><body>{index_body}</body></html>")
    write(site / "norway" / "about.html", '<html><body><h1 id="top">About</h1></body></html>')
    write(site / "assets" / "x.css", "body {}")
    return site


def test_good_relative_links_pass(tmp_path: Path) -> None:
    site = make_site(
        tmp_path,
        '<a href="about.html">About</a><link rel="stylesheet" href="../assets/x.css">',
    )

    result = checker.scan_site(site, ["norway"])

    assert result == {"pages": 2, "links": 2, "problems": []}


def test_missing_page_is_reported(tmp_path: Path) -> None:
    site = make_site(tmp_path, '<a href="missing.html">Gone</a>')

    result = checker.scan_site(site, ["norway"])

    assert result["problems"] == ["norway/index.html -> missing.html: missing file"]


def test_extensionless_link_resolves_to_html(tmp_path: Path) -> None:
    site = make_site(tmp_path, '<a href="./about">About</a>')

    assert checker.scan_site(site, ["norway"])["problems"] == []


def test_directory_link_resolves_to_index(tmp_path: Path) -> None:
    site = make_site(tmp_path, '<a href="../norway/">Home</a><a href="/norway/">Root</a>')
    write(site / "norway" / "index.html", "<html></html>")

    assert checker.scan_site(site, ["norway"])["problems"] == []


def test_good_and_missing_fragments(tmp_path: Path) -> None:
    site = make_site(
        tmp_path,
        '<h2 id="intro">Intro</h2>'
        '<a href="#intro">here</a>'
        '<a href="#nope">there</a>'
        '<a href="about.html#top">good other page</a>'
        '<a href="about.html#gone">bad other page</a>',
    )

    result = checker.scan_site(site, ["norway"])

    assert result["problems"] == [
        "norway/index.html -> #nope: missing anchor",
        "norway/index.html -> about.html#gone: missing anchor",
    ]


def test_fragment_on_non_html_target_is_not_checked(tmp_path: Path) -> None:
    site = make_site(tmp_path, '<a href="../assets/x.css#anything">css</a>')

    assert checker.scan_site(site, ["norway"])["problems"] == []


def test_missing_asset_is_reported(tmp_path: Path) -> None:
    site = make_site(tmp_path, '<img src="../assets/none.png" alt="">')

    result = checker.scan_site(site, ["norway"])

    assert result["problems"] == ["norway/index.html -> ../assets/none.png: missing file"]


def test_external_and_empty_links_are_ignored(tmp_path: Path) -> None:
    site = make_site(
        tmp_path,
        '<a href="https://example.org/a">x</a>'
        '<a href="http://example.org/b">x</a>'
        '<a href="mailto:someone@example.org">x</a>'
        '<a href="tel:+100">x</a>'
        '<a href="javascript:void(0)">x</a>'
        '<script src="//cdn.example.org/lib.js"></script>'
        '<img src="data:image/png;base64,AAAA" alt="">'
        '<a href="">empty</a>'
        '<a href="   ">blank</a>'
        '<a name="no-href">x</a>',
    )

    result = checker.scan_site(site, ["norway"])

    assert result == {"pages": 2, "links": 0, "problems": []}


def test_only_top_level_pages_of_each_region_are_scanned(tmp_path: Path) -> None:
    site = make_site(tmp_path, "")
    write(site / "norway" / "nested" / "deep.html", '<a href="missing.html">x</a>')

    assert checker.scan_site(site, ["norway"])["problems"] == []


def test_missing_region_folder_is_a_problem(tmp_path: Path) -> None:
    site = make_site(tmp_path, "")

    result = checker.scan_site(site, ["norway", "belgium"])

    assert result["problems"] == ["belgium/: missing region folder"]


def test_global_reference_pages_check_cross_links_and_require_both_routes(tmp_path: Path) -> None:
    write(tmp_path / "about.html", '<a href="./methods#scope">Methods</a>')
    result = checker.scan_site(tmp_path, [], global_reference=True)
    assert "methods.html: missing global reference page" in result["problems"]
    write(tmp_path / "methods.html", '<h1 id="scope">Scope</h1>')
    assert checker.scan_site(tmp_path, [], global_reference=True) == {
        "pages": 2,
        "links": 1,
        "problems": [],
    }


def test_main_exit_zero_and_summary_line(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    site = make_site(tmp_path, '<a href="about.html">About</a>')

    code = checker.main(["--site", str(site), "--region", "norway"])

    assert code == 0
    assert capsys.readouterr().out.strip() == ("region links: 2 pages, 1 links checked, 0 problems")


def test_main_exit_one_and_problem_lines(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    site = make_site(tmp_path, '<a href="missing.html">Gone</a>')

    code = checker.main(["--site", str(site), "--region", "norway"])

    assert code == 1
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines == [
        "norway/index.html -> missing.html: missing file",
        "region links: 2 pages, 1 links checked, 1 problems",
    ]


def test_default_regions_are_norway_and_belgium(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    site = make_site(tmp_path, "")

    code = checker.main(["--site", str(site)])

    assert code == 1
    assert "belgium/: missing region folder" in capsys.readouterr().out


def test_missing_site_directory_is_a_usage_error(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as error:
        checker.main(["--site", str(tmp_path / "absent")])

    assert error.value.code == 2
