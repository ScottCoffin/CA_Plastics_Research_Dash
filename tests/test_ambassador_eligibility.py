"""Tests for the combined ambassador eligibility file (scripts/build_ambassador_regions.py)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_ambassador_regions.py"


def _load_script():
    import importlib.util

    spec = importlib.util.spec_from_file_location("build_ambassador_regions", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


script = _load_script()


def _write_region(site: Path, slug: str, payload: dict) -> None:
    folder = site / slug
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ambassador_institutions.json").write_text(json.dumps(payload), encoding="utf-8")


@pytest.fixture
def site(tmp_path: Path) -> Path:
    root = tmp_path / "site_data"
    _write_region(
        root,
        "norway",
        {
            "schema": "x",
            "generated_at": "2026-01-01",
            "region": "norway",
            "rule": "r",
            "min_works": 5,
            "eligible_types": ["education"],
            "trusted_email_suffixes": ["ntnu.no"],
            "institutions": [
                {
                    "id": "I1",
                    "name": "NTNU",
                    "type": "education",
                    "works": 337,
                    "domains": ["ntnu.no"],
                    "needs_domain": False,
                    "ror": "https://ror.org/x",
                    "acronyms": ["NTNU"],
                    "aliases": [],
                    "source": "openalex",
                },
                {
                    "id": "I2",
                    "name": "Uni Bergen",
                    "type": "education",
                    "works": 10,
                    "domains": [],
                    "needs_domain": True,
                    "ror": None,
                    "acronyms": [],
                    "aliases": ["UiB"],
                    "source": "openalex",
                },
            ],
        },
    )
    _write_region(root, "belgium", {"institutions": []})
    return root


def _payload(*slugs: str) -> dict:
    return {"regions": [{"slug": slug} for slug in slugs]}


def test_slim_keys_and_order(site: Path) -> None:
    out = script.build_eligibility(_payload("norway"), site_data=site)
    assert out["schema"] == "amb-eligibility-v1"
    norway = out["regions"]["norway"]
    assert norway["trusted_email_suffixes"] == ["ntnu.no"]
    first, second = norway["institutions"]
    assert list(first) == ["id", "name", "type", "domains", "acronyms"]
    assert first == {
        "id": "I1",
        "name": "NTNU",
        "type": "education",
        "domains": ["ntnu.no"],
        "acronyms": ["NTNU"],
    }
    assert "works" not in first and "ror" not in first and "source" not in first
    assert second == {"id": "I2", "name": "Uni Bergen", "type": "education", "aliases": ["UiB"]}


def test_empty_lists_are_omitted(site: Path) -> None:
    out = script.build_eligibility(_payload("belgium"), site_data=site)
    assert out["regions"]["belgium"] == {"trusted_email_suffixes": [], "institutions": []}


def test_missing_file_gives_empty_entry(site: Path) -> None:
    out = script.build_eligibility(_payload("france"), site_data=site)
    assert out["regions"]["france"] == {"trusted_email_suffixes": [], "institutions": []}


def test_regions_follow_payload_order(site: Path) -> None:
    out = script.build_eligibility(_payload("norway", "belgium", "france"), site_data=site)
    assert list(out["regions"]) == ["norway", "belgium", "france"]


def test_render_keeps_institution_key_order(site: Path) -> None:
    text = script.render_eligibility(script.build_eligibility(_payload("norway"), site_data=site))
    assert text.endswith("}\n") and "\r" not in text
    assert text.index('"id"') < text.index('"name"') < text.index('"domains"')


def test_check_passes_on_committed_files() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--check"],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_committed_eligibility_matches_listed_regions() -> None:
    regions = json.loads(
        (ROOT / "site/data/global/ambassador_regions.json").read_text(encoding="utf-8")
    )
    eligibility = json.loads(
        (ROOT / "site/data/global/ambassador_eligibility.json").read_text(encoding="utf-8")
    )
    assert eligibility["schema"] == "amb-eligibility-v1"
    assert list(eligibility["regions"]) == [r["slug"] for r in regions["regions"]]
