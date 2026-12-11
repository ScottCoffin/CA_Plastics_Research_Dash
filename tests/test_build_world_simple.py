"""Deterministic size and feature contract for the reduced Explore/Groups world map."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "build_world_simple", ROOT / "scripts" / "build_world_simple.py"
)
assert _SPEC and _SPEC.loader
build_world_simple = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(build_world_simple)


def test_simplified_world_is_deterministic_and_within_budget() -> None:
    source = json.loads((ROOT / "site/assets/world/world.json").read_text(encoding="utf-8"))
    output = (ROOT / "site/assets/world/world_simple.json").read_bytes()
    generated = build_world_simple.canonical_json(build_world_simple.simplify_payload(source))

    assert generated == output
    assert len(output) <= build_world_simple.TARGET_BYTES


def test_simplified_world_keeps_country_ids_properties_and_markers() -> None:
    source = json.loads((ROOT / "site/assets/world/world.json").read_text(encoding="utf-8"))
    simple = json.loads((ROOT / "site/assets/world/world_simple.json").read_text(encoding="utf-8"))

    assert [country["id"] for country in simple["countries"]] == [
        country["id"] for country in source["countries"]
    ]
    for original, reduced in zip(source["countries"], simple["countries"], strict=True):
        assert {key: value for key, value in reduced.items() if key != "d"} == {
            key: value for key, value in original.items() if key != "d"
        }
        assert reduced["d"].count("M") == original["d"].count("M")
        assert reduced["d"].startswith("M") and reduced["d"].endswith("Z")
    assert simple["small"] == source["small"]
