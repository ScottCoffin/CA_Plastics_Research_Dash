from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_CHECK = ROOT / "tests" / "framework_scope_module_runtime.mjs"
TEMPLATES = ROOT / "framework" / "src" / "[scope]"


def test_scope_module_runtime() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    result = subprocess.run(
        [node, str(RUNTIME_CHECK)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert "scope module runtime checks passed" in result.stdout


def test_module_templates_mount_scope_shell_and_module() -> None:
    labels = {
        "monitoring": "Monitoring",
        "funding": "Funding",
        "policy": "Policy",
        "resources": "Related resources",
    }
    for key, label in labels.items():
        text = (TEMPLATES / f"{key}.md").read_text(encoding="utf-8")
        assert f"title: {label} in ATLAS-SCOPE-NAME-TOKEN" in text
        assert f'<div data-scope-shell="{key}"></div>' in text
        assert "import {mountScopeShell}" in text
        assert (
            f'mountScopeModule(document.querySelector("#scope-module-content"), "{key}", scope)'
            in text
        )
