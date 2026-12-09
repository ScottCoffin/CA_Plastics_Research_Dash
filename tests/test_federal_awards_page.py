from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "framework" / "src" / "funding.md"


def test_federal_awards_page_section_and_script() -> None:
    page = PAGE.read_text(encoding="utf-8")
    assert "Federal funding on plastics: open calls and awards" in page
    assert '<h2 id="federal-awards-heading">Federal awards on plastics</h2>' in page
    assert '<div id="federal-awards">' in page, "only the count line is a live region"
    assert 'id="federal-awards-date"' in page
    assert 'import {mountFederalAwards} from "./components/federal_awards.js";' in page
    assert "mountFederalAwards(federalAwardsContainer)" in page
    assert 'href="https://plastiverse.live/funding"' in page


def test_funding_page_front_matter_parses_as_yaml() -> None:
    # An unquoted ": " in the title once broke the front matter and leaked it into the page.
    page = PAGE.read_text(encoding="utf-8")
    _, front_matter, _ = page.split("---\n", 2)
    meta = yaml.safe_load(front_matter)
    assert meta["title"] == "Federal funding on plastics: open calls and awards · Plastiverse Live"
    assert meta["sidebar"] is False


def test_framework_federal_awards_runtime() -> None:
    node = shutil.which("node")
    assert node, "Node.js is required for tests/framework_federal_awards_runtime.mjs"
    subprocess.run(
        [node, str(ROOT / "tests" / "framework_federal_awards_runtime.mjs")],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
