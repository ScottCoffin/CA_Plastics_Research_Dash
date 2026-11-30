from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _module():
    spec = importlib.util.spec_from_file_location(
        "write_r2_gitignore", ROOT / "scripts" / "write_r2_gitignore.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_committed_ignore_file_is_current() -> None:
    assert _module().main(["--check"]) == 0


def test_only_r2_tier_regions_are_listed() -> None:
    text = (ROOT / "site" / "data" / ".gitignore").read_text(encoding="utf-8")
    entries = [line for line in text.splitlines() if line.startswith("/")]
    slugs = {line.split("/")[1] for line in entries}
    # Pages-tier regions commit their bulky folders, so they must never be ignored.
    for pages_region in ("california", "norway", "kenya", "thailand"):
        assert pages_region not in slugs
    assert "/china/authors/" in entries
