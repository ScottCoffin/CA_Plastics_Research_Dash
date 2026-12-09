"""Runtime and template integration checks for honest notes on generated region pages."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "tests" / "framework_region_notes_runtime.mjs"
TEMPLATES = ROOT / "framework" / "src" / "[scope]"


def test_region_note_runtime_and_template_mounts() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    result = subprocess.run(
        [node, str(RUNTIME)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]

    for template in TEMPLATES.glob("*.md"):
        # EM-SCOPE-3: About and Glossary became short pages that point at the global ones.
        # EM-SCOPE-4 module pages carry their own caveat instead of a data-view note.
        if template.name in {
            "routes.json",
            "about.md",
            "glossary.md",
            "monitoring.md",
            "funding.md",
            "policy.md",
            "resources.md",
        }:
            continue
        source = template.read_text(encoding="utf-8")
        assert 'from "../components/region_notes.js"' in source, template.name
        assert "mountRegionNote(" in source, template.name
        assert 'class="rg-note-slot" data-region-note=' in source, template.name


def test_aggregate_scopes_read_their_network_from_views() -> None:
    # World and continent scopes publish network.json under views/ (EM-SCOPE-3 slice 4 layout).
    source = (ROOT / "framework" / "src" / "components" / "region_notes.js").read_text(
        encoding="utf-8"
    )
    assert 'kind === "world" || kind === "continent" ? "views/network.json"' in source
