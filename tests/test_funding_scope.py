"""Funding scope adapters and the shared regional funding frame."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "tests" / "funding_scope_runtime.mjs"


def test_funding_scope_runtime() -> None:
    node = shutil.which("node")
    assert node, "Node.js is required for tests/funding_scope_runtime.mjs"
    subprocess.run([node, str(RUNTIME)], cwd=ROOT, check=True)


def test_region_pages_use_one_shared_funding_frame() -> None:
    california = (ROOT / "framework/src/california/funding.md").read_text(encoding="utf-8")
    template = (ROOT / "framework/src/[scope]/funding.md").read_text(encoding="utf-8")
    scope = (ROOT / "framework/src/components/funding_scope.js").read_text(encoding="utf-8")
    # California keeps static markup (SEO, no first-paint flash); region pages render the shell.
    assert '<div id="funding-root">' in california
    ca_mount = 'mountFunding(document.querySelector("#funding-root"), {scope: "california"})'
    assert ca_mount in california
    assert "renderFundingMarkup(scope)" in template
    assert 'mountFunding(document.querySelector("#funding-root"), {scope})' in template
    assert (
        'mountScopeModule(document.querySelector("#scope-module-content"), "funding", scope)'
        in template
    )
    assert 'title: "Funding in United States"' in scope
