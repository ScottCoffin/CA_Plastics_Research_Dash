"""Aggregate scopes remain excluded from ambassador enrollment and Worker deployment."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_ambassador_regions_slice3", ROOT / "scripts" / "build_ambassador_regions.py"
)
assert SPEC and SPEC.loader
BUILD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILD)


def test_worker_deployed_regions_rejects_aggregate_slugs(tmp_path: Path) -> None:
    deployed = tmp_path / "deployed.json"
    deployed.write_text(json.dumps({"regions": ["norway", "asia"]}), encoding="utf-8")
    with pytest.raises(ValueError, match="asia"):
        BUILD.worker_regions(deployed)


def test_ambassador_registry_rejects_aggregate_kinds() -> None:
    with pytest.raises(ValueError, match="aggregate scopes"):
        BUILD.build({"regions": [{"slug": "asia", "kind": "continent"}]}, accepted=frozenset())
