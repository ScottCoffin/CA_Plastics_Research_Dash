"""ALERTS-GLOBAL slice 4c: /updates entry points stay behind one OFF switch (updates_entry.js)."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "framework" / "src"
MODULE = SRC / "components" / "updates_entry.js"
RUNTIME_CHECK = ROOT / "tests" / "framework_updates_entry_runtime.mjs"

# Each entry point page and the slot or landing marker it renders into.
ENTRY_PAGES = {
    SRC / "index.md": ["components/updates_entry.js", "data-updates-weekly"],
    SRC / "groups.md": ["components/updates_entry.js", 'data-updates-entry="groups"'],
    ROOT / "framework" / "src" / "[scope]" / "index.md": [
        "components/updates_entry.js",
        'data-updates-entry="region"',
    ],
    SRC / "california" / "index.md": ["components/updates_entry.js", 'data-updates-entry="region"'],
    SRC / "author.md": ["components/updates_entry.js", 'data-updates-entry="author"'],
    ROOT / "framework" / "src" / "[scope]" / "institution.md": [
        "components/updates_entry.js",
        'data-updates-entry="institution"',
    ],
    SRC / "california" / "institution.md": [
        "components/updates_entry.js",
        'data-updates-entry="institution"',
    ],
}


def test_switch_is_declared_on() -> None:
    # Owner said "open updates" on 2026-12-08; the Worker ALERTS_OPEN is "true" in the same commit.
    js = MODULE.read_text(encoding="utf-8")
    assert re.search(r"^export const UPDATES_OPEN = true;$", js, re.MULTILINE)
    assert "ALERTS_OPEN" in js  # the go/no-go comment names the Worker switch


def test_module_touches_no_dom() -> None:
    js = MODULE.read_text(encoding="utf-8")
    assert "document." not in js
    assert "window." not in js


@pytest.mark.parametrize(
    "page", sorted(ENTRY_PAGES, key=str), ids=lambda p: p.relative_to(ROOT).as_posix()
)
def test_entry_page_wires_the_module_and_a_hidden_slot(page: Path) -> None:
    text = page.read_text(encoding="utf-8")
    for needle in ENTRY_PAGES[page]:
        assert needle in text, f"{needle} missing from {page.name}"


def test_landing_points_to_shared_updates_while_switch_is_off() -> None:
    text = (SRC / "index.md").read_text(encoding="utf-8")
    assert "Weekly email (soon), " in text
    assert 'href="./updates">choose topics, places, people and journals</a>' in text
    assert 'href="./feed.xml"' not in text
    assert "ntfy.sh/plastiverse-california" not in text


def test_no_page_hard_codes_the_switch_on() -> None:
    for page in ENTRY_PAGES:
        assert "UPDATES_OPEN = true" not in page.read_text(encoding="utf-8")


def test_node_runtime_updates_entry_helpers() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.fail(
            "Node.js is required for the updates entry runtime check; install Node.js 20 or newer."
        )
    result = subprocess.run(
        [node, str(RUNTIME_CHECK)], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert "writes nothing when closed, unknown or without a slot" in result.stdout
