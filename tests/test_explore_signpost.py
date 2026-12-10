"""Runtime and source checks for the shared Explore deep dive signpost."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_CHECK = ROOT / "tests" / "explore_signpost_runtime.mjs"


def test_node_runtime_signpost_cases() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.fail("Node.js is required for the Explore signpost runtime check.")
    result = subprocess.run(
        [node, str(RUNTIME_CHECK)], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert "ok explore signpost" in result.stdout


def test_signpost_is_mounted_after_each_panel_renderer() -> None:
    source = (ROOT / "framework" / "src" / "components" / "explore.js").read_text(encoding="utf-8")
    renderer = (ROOT / "framework" / "src" / "components" / "explore_signpost.js").read_text(
        encoding="utf-8"
    )
    assert "mountExploreSignpost(el," in source
    assert 'panel.querySelector("h2")' in renderer
    assert 'aria-hidden="true"' in renderer


def test_phone_signpost_link_meets_target_size() -> None:
    css = (ROOT / "framework" / "src" / "components" / "explore.css").read_text(encoding="utf-8")
    phone_rules = css.split("@media (max-width: 390px)", 1)[1].split("}", 2)[1]
    assert "min-height: 44px" in phone_rules
    assert "width: 100%" in phone_rules
