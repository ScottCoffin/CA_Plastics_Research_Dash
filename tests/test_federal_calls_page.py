from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "framework" / "src" / "funding.md"


def _between(text: str, start: str, end: str) -> str:
    return text[text.index(start) : text.index(end, text.index(start)) + len(end)]


def test_federal_funding_page_shell_and_metadata() -> None:
    page = PAGE.read_text(encoding="utf-8")
    groups = (ROOT / "framework" / "src" / "groups.md").read_text(encoding="utf-8")
    updates = (ROOT / "framework" / "src" / "updates.md").read_text(encoding="utf-8")
    assert 'href="https://plastiverse.live/funding"' in page
    assert "noindex" not in page.casefold()
    assert '<div class="gx">' in page
    assert _between(page, '<header class="top">', "</header>") == _between(
        updates, '<header class="top">', "</header>"
    )
    assert _between(page, '<footer class="foot" id="updates">', "</footer>") == _between(
        groups, '<footer class="foot" id="updates">', "</footer>"
    )
    assert '<link rel="stylesheet" href="./components/explore.css">' in page
    assert '<style>@import url("./assets/region_shell.css");</style>' in page
    assert '<h1 id="funding-title">Federal funding on plastics: open calls and awards</h1>' in page
    for source_url in (
        "https://www.grants.gov/",
        "https://www.epa.gov/research-grants/research-funding-opportunities",
        "https://serdp-estcp.mil/workwithus/",
    ):
        assert source_url in page
    assert "refreshed weekly" in page
    assert "filtered for plastics relevance and may miss relevant opportunities" in page


def test_california_funding_links_to_national_calls() -> None:
    page = (ROOT / "framework" / "src" / "california" / "funding.md").read_text(encoding="utf-8")
    assert page.count("Federal calls across the United States") == 1
    assert '<h2 id="open-calls-heading">Open funding calls</h2>' in page
    link = (
        '<p class="data-note"><a href="../funding">Federal calls across the United States</a></p>'
    )
    assert link in page


def test_framework_federal_calls_runtime() -> None:
    node = shutil.which("node")
    assert node, "Node.js is required for tests/framework_federal_calls_runtime.mjs"
    subprocess.run(
        [node, str(ROOT / "tests" / "framework_federal_calls_runtime.mjs")],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
