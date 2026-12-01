"""Offline tests for scripts/build_author_photos.py and the committed photo file."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
_spec = importlib.util.spec_from_file_location(
    "build_author_photos", ROOT / "scripts" / "build_author_photos.py"
)
bap = importlib.util.module_from_spec(_spec)
sys.modules["build_author_photos"] = bap
_spec.loader.exec_module(bap)


def _binding(key: str, value: str, item: str, image: str | None) -> dict:
    b = {key: {"value": value}, "item": {"value": f"http://www.wikidata.org/entity/{item}"}}
    if image:
        b["image"] = {"value": f"http://commons.wikimedia.org/wiki/Special:FilePath/{image}"}
    return b


def test_pick_image_requires_one_item_and_one_image() -> None:
    payload = {
        "results": {
            "bindings": [
                _binding("oa", "https://openalex.org/A1", "Q1", "One.jpg"),
                _binding("oa", "https://openalex.org/A2", "Q2", "Two.jpg"),
                _binding("oa", "https://openalex.org/A2", "Q2", "Three.jpg"),
                _binding("oa", "https://openalex.org/A3", "Q3", "Four.jpg"),
                _binding("oa", "https://openalex.org/A3", "Q4", "Five.jpg"),
            ]
        }
    }
    matches = bap.parse_matches(payload, "oa")
    assert bap.pick_image(matches["https://openalex.org/A1"]) == "One.jpg"
    assert bap.pick_image(matches["https://openalex.org/A2"]) is None
    assert bap.pick_image(matches["https://openalex.org/A3"]) is None


def test_make_entry_keeps_open_licences_only() -> None:
    base = {
        "thumb_url": "https://thumb.wikimedia.org/wikipedia/commons/thumb/3/35/a.jpg/250px-a.jpg?utm_source=x",
        "description_url": "https://commons.wikimedia.org/wiki/File:a.jpg",
        "artist": "Ann",
    }
    for short in ("CC BY 4.0", "CC BY-SA 3.0", "CC0", "Public domain"):
        entry, reason = bap.make_entry(
            {**base, "license_short": short, "license_url": "https://example.org/l"}
        )
        assert reason == "kept" and entry["credit"] == "Ann"
        assert (
            entry["thumb_url"]
            == "https://upload.wikimedia.org/wikipedia/commons/thumb/3/35/a.jpg/250px-a.jpg"
        )
    for short in ("CC BY-NC 4.0", "CC BY-ND 2.0", "Fair use", ""):
        assert bap.make_entry({**base, "license_short": short})[0] is None
    assert (
        bap.make_entry(
            {**base, "license_short": "CC BY 4.0", "thumb_url": "https://evil.test/a.jpg"}
        )[1]
        == "no_thumbnail"
    )


def test_orcid_query_is_batched_values_for_people() -> None:
    query = bap.orcid_query(["0000-0001-2345-6789"])
    assert '"0000-0001-2345-6789"' in query and "wdt:P31 wd:Q5" in query


def test_committed_file_is_valid() -> None:
    assert bap.check() == []
    doc = json.loads(bap.OUTPUT_PATH.read_text(encoding="utf-8"))
    assert doc["schema_version"] == "author-photos-v1"
    assert doc["authors"]


def test_node_runtime() -> None:
    script = ROOT / "tests" / "framework_author_photos_runtime.mjs"
    result = subprocess.run(
        ["node", str(script)], capture_output=True, text=True, cwd=ROOT, timeout=60
    )
    assert result.returncode == 0, result.stderr + result.stdout
