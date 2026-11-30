"""Runtime and template integration checks for honest notes on generated region pages."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "tests" / "framework_region_notes_runtime.mjs"
TEMPLATES = ROOT / "framework" / "region_templates"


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
        if template.name in {"routes.json", "about.md", "glossary.md"}:
            continue
        source = template.read_text(encoding="utf-8")
        assert 'from "../components/region_notes.js"' in source, template.name
        assert "mountRegionNote(" in source, template.name
        assert 'class="rg-note-slot" data-region-note=' in source, template.name
