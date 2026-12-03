"""Explore continent data loads lazily and adapts to the panel sample shape."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "framework/src/components/explore.js"
RUNTIME_CHECK = ROOT / "tests/framework_explore_continent_runtime.mjs"


def test_continent_payload_is_loaded_once_and_active_panel_renders_again() -> None:
    js = MODULE.read_text(encoding="utf-8")
    assert 'fetch(globalDataUrl(`scopes/${slug}.json`), {cache: "no-cache"})' in js
    assert "const continentLoads = new Map()" in js
    assert "scope.name === name && tab === activeTab) renderPanel()" in js
    assert "could not load. Reload the page to try again." in js
    assert "Loading ${esc(what.toLowerCase())} for ${esc(scope.name)}." in js
    assert "function countryNetworkPanel(el, aggregate = null)" in js


def test_continent_adapter_runtime() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.fail("Node.js is required for the Explore continent runtime check.")
    result = subprocess.run(
        [node, str(RUNTIME_CHECK)], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert "ok explore continent data" in result.stdout
