"""Tests for scripts/add_registry_countries.py (GP-SCALE-2 registry rollout)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest
import yaml

from atlas.regions.registry import load_registry, parse_registry

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "add_registry_countries.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("add_registry_countries", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


script = _load_script()

TINY_REGISTRY = """\
# Region registry test fixture. Comment line must survive.
schema_version: 1
regions:
  - slug: global
    name: Global
    tier: root
    parent: null
    status: active
    predicate: null

  # California keeps its own subdivision rules and does not cover the US.
  - slug: california
    name: California
    tier: A
    parent: null
    status: active
    site_data_dir: site/data/california
    predicate:
      ror_subdivision_codes: ["CA"]
      country_codes: ["US"]

  - slug: fiji
    name: Fiji
    tier: C
    parent: null
    status: planned
    site_data_dir: site/data/fiji
    predicate:
      country_codes: ["FJ"]
"""

EXPLORE = {
    "countries": [
        {"iso": "FJ", "name": "Fiji", "works": 3},
        {"iso": "US", "name": "United States", "works": 900},
        {"iso": "CI", "name": "Côte d'Ivoire", "works": 12},
        {"iso": "TR", "name": "Türkiye", "works": 60},
        {"iso": "XX", "name": "Pseudo region", "works": 5},
        {"iso": "KE", "name": "Kenya", "works": 70},
        {"iso": "TC", "name": "TC", "works": 0},
    ]
}
COUNTRIES = {
    "countries": [
        {"iso": "FJ", "name": "Fiji", "works_total": 3},
        {"iso": "US", "name": "United States", "works_total": 900},
        {"iso": "CI", "name": "Côte d'Ivoire", "works_total": 12},
        {"iso": "TR", "name": "Türkiye", "works_total": 60},
        {"iso": "KE", "name": "Kenya", "works_total": 70},
        {"iso": "TC", "name": "TC", "works_total": 49},
    ]
}


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    """A tiny registry, fixture country files and an empty framework/src."""
    (tmp_path / "regions").mkdir()
    (tmp_path / "regions" / "_registry.yml").write_text(TINY_REGISTRY, encoding="utf-8")
    (tmp_path / "explore.json").write_text(json.dumps(EXPLORE), encoding="utf-8")
    (tmp_path / "countries.json").write_text(json.dumps(COUNTRIES), encoding="utf-8")
    (tmp_path / "global_counts.json").write_text(
        json.dumps({"total_by_country": {}}), encoding="utf-8"
    )
    (tmp_path / "framework" / "src").mkdir(parents=True)
    return tmp_path


def _args(workdir: Path, *extra: str) -> list[str]:
    return [
        "--registry",
        str(workdir / "regions" / "_registry.yml"),
        "--explore",
        str(workdir / "explore.json"),
        "--countries",
        str(workdir / "countries.json"),
        "--counts",
        str(workdir / "global_counts.json"),
        "--framework-src",
        str(workdir / "framework" / "src"),
        *extra,
    ]


def _registry_text(workdir: Path) -> str:
    return (workdir / "regions" / "_registry.yml").read_text(encoding="utf-8")


def by_slug_tier(workdir: Path) -> dict[str, str]:
    registry = load_registry(workdir / "regions" / "_registry.yml")
    return {region.slug: region.tier for region in registry.regions}


def test_slug_folding_strips_accents_and_hyphenates():
    assert script.slugify("Côte d'Ivoire") == "cote-d-ivoire"
    assert script.slugify("Türkiye") == "turkiye"
    assert script.slugify("São Tomé and Príncipe") == "sao-tome-and-principe"
    assert script.slugify("U.S. Virgin Is.") == "u-s-virgin-is"


def test_tier_rule_is_b_at_fifty_works_else_c():
    assert script.tier_for(50) == "B"
    assert script.tier_for(49) == "C"
    assert script.tier_for(0) == "C"


def test_dry_run_adds_nothing_and_lists_candidates(workdir, capsys):
    before = _registry_text(workdir)
    assert script.main(_args(workdir, "--dry-run")) == 0
    assert _registry_text(workdir) == before
    out = capsys.readouterr().out
    assert "would add 5 of 5" in out
    assert "kenya  tier B" in out
    assert "turks-and-caicos-islands" in out
    assert "united-states" in out
    assert "cote-d-ivoire" in out
    assert "turkiye" in out


def test_write_appends_text_and_preserves_existing_lines(workdir):
    before = _registry_text(workdir)
    assert script.main(_args(workdir)) == 0
    after = _registry_text(workdir)
    assert after.startswith(before)
    assert "# Region registry test fixture. Comment line must survive." in after
    registry = parse_registry(yaml.safe_load(after))
    slugs = [region.slug for region in registry.regions]
    assert slugs[:3] == ["global", "california", "fiji"]
    # New entries are alphabetical by name: Côte d'Ivoire, Türkiye, Turks and Caicos, United States.
    assert slugs[3:] == [
        "cote-d-ivoire",
        "kenya",
        "turkiye",
        "turks-and-caicos-islands",
        "united-states",
    ]


def test_new_entries_have_planned_shape_and_tiers(workdir):
    script.main(_args(workdir))
    registry = load_registry(workdir / "regions" / "_registry.yml")
    by_slug = {region.slug: region for region in registry.regions}
    turkiye = by_slug["turkiye"]
    assert (turkiye.tier, turkiye.status, turkiye.parent) == ("B", "planned", None)
    assert turkiye.site_data_dir == "site/data/turkiye"
    assert turkiye.name == "Türkiye"
    assert by_slug["cote-d-ivoire"].tier == "C"
    assert by_slug["cote-d-ivoire"].predicate.country_codes == ("CI",)


def test_united_states_is_added_and_california_stays_a_subdivision(workdir):
    script.main(_args(workdir))
    registry = load_registry(workdir / "regions" / "_registry.yml")
    by_slug = {region.slug: region for region in registry.regions}
    assert by_slug["united-states"].predicate.country_codes == ("US",)
    assert by_slug["california"].predicate.ror_subdivision_codes == ("CA",)


def test_pseudo_country_and_non_iso_entries_are_skipped(workdir):
    script.main(_args(workdir))
    slugs = {r.slug for r in load_registry(workdir / "regions" / "_registry.yml").regions}
    assert "pseudo-region" not in slugs
    assert "tc" not in slugs
    assert by_slug_tier(workdir)["turks-and-caicos-islands"] == "C"


def test_second_run_is_idempotent(workdir, capsys):
    script.main(_args(workdir))
    once = _registry_text(workdir)
    assert script.main(_args(workdir)) == 0
    assert _registry_text(workdir) == once
    assert "nothing to add" in capsys.readouterr().out


def test_limit_adds_only_the_first_new_countries(workdir):
    assert script.main(_args(workdir, "--limit", "1")) == 0
    slugs = [r.slug for r in load_registry(workdir / "regions" / "_registry.yml").regions]
    assert slugs[-1] == "cote-d-ivoire"
    assert "turkiye" not in slugs
    # The next run picks up the rest.
    assert script.main(_args(workdir, "--limit", "5")) == 0
    slugs = [r.slug for r in load_registry(workdir / "regions" / "_registry.yml").regions]
    assert slugs[-5:] == [
        "cote-d-ivoire",
        "kenya",
        "turkiye",
        "turks-and-caicos-islands",
        "united-states",
    ]


def test_skip_holds_countries_back_and_rejects_unknown_slugs(workdir):
    assert script.main(_args(workdir, "--limit", "2", "--skip", "kenya")) == 0
    slugs = [r.slug for r in load_registry(workdir / "regions" / "_registry.yml").regions]
    assert slugs[-2:] == ["cote-d-ivoire", "turkiye"]
    before = _registry_text(workdir)
    assert script.main(_args(workdir, "--skip", "atlantis")) == 2
    assert _registry_text(workdir) == before


def test_limit_zero_adds_nothing_and_negative_is_refused(workdir):
    before = _registry_text(workdir)
    assert script.main(_args(workdir, "--limit", "0")) == 0
    assert _registry_text(workdir) == before
    assert script.main(_args(workdir, "--limit", "-1")) == 2
    assert _registry_text(workdir) == before


def test_check_exits_one_while_missing_and_zero_after_write(workdir):
    before = _registry_text(workdir)
    assert script.main(_args(workdir, "--check")) == 1
    assert _registry_text(workdir) == before
    script.main(_args(workdir))
    assert script.main(_args(workdir, "--check")) == 0


def test_counts_only_country_is_proposed_and_check_exits_one(workdir, capsys):
    (workdir / "global_counts.json").write_text(
        json.dumps({"total_by_country": {"CK": 18}}), encoding="utf-8"
    )
    assert script.main(_args(workdir, "--dry-run")) == 0
    assert "cook-islands  tier C  CK  Cook Islands" in capsys.readouterr().out
    assert script.main(_args(workdir, "--check")) == 1


def test_zero_work_counts_code_is_ignored(workdir, capsys):
    (workdir / "global_counts.json").write_text(
        json.dumps({"total_by_country": {"CK": 0}}), encoding="utf-8"
    )
    assert script.main(_args(workdir, "--dry-run")) == 0
    assert "cook-islands" not in capsys.readouterr().out


def test_unknown_counts_code_without_name_is_refused(workdir, capsys):
    (workdir / "global_counts.json").write_text(
        json.dumps({"total_by_country": {"QQ": 3}}), encoding="utf-8"
    )
    assert script.main(_args(workdir, "--dry-run")) == 2
    assert "QQ has no name" in capsys.readouterr().err


def test_pseudo_codes_from_counts_are_skipped(workdir, capsys):
    (workdir / "global_counts.json").write_text(
        json.dumps({"total_by_country": {"XX": 3, "EU": 5}}), encoding="utf-8"
    )
    assert script.main(_args(workdir, "--dry-run")) == 0
    out = capsys.readouterr().out
    assert "pseudo-region" not in out
    assert "european-union" not in out


def test_collision_with_framework_route_is_refused(workdir):
    explore = json.loads((workdir / "explore.json").read_text(encoding="utf-8"))
    explore["countries"].append({"iso": "ZM", "name": "Explore", "works": 1})
    (workdir / "explore.json").write_text(json.dumps(explore), encoding="utf-8")
    before = _registry_text(workdir)
    assert script.main(_args(workdir)) == 2
    assert _registry_text(workdir) == before


def test_collision_with_framework_folder_is_refused(workdir):
    (workdir / "framework" / "src" / "samoa").mkdir()
    explore = json.loads((workdir / "explore.json").read_text(encoding="utf-8"))
    explore["countries"].append({"iso": "WS", "name": "Samoa", "works": 1})
    (workdir / "explore.json").write_text(json.dumps(explore), encoding="utf-8")
    before = _registry_text(workdir)
    assert script.main(_args(workdir, "--dry-run")) == 2
    assert script.main(_args(workdir)) == 2
    assert _registry_text(workdir) == before


def test_duplicate_slug_between_two_countries_is_refused(workdir):
    explore = json.loads((workdir / "explore.json").read_text(encoding="utf-8"))
    explore["countries"].append({"iso": "QA", "name": "Turkiye", "works": 1})
    (workdir / "explore.json").write_text(json.dumps(explore), encoding="utf-8")
    before = _registry_text(workdir)
    assert script.main(_args(workdir)) == 2
    assert _registry_text(workdir) == before


def test_slug_matching_existing_registry_entry_is_refused(workdir):
    explore = json.loads((workdir / "explore.json").read_text(encoding="utf-8"))
    explore["countries"].append({"iso": "ZM", "name": "Fiji Islands", "works": 1})
    explore["countries"].append({"iso": "ZN", "name": "Fiji", "works": 1})
    (workdir / "explore.json").write_text(json.dumps(explore), encoding="utf-8")
    before = _registry_text(workdir)
    assert script.main(_args(workdir)) == 2
    assert _registry_text(workdir) == before


def test_crlf_registry_keeps_crlf_for_appended_lines(workdir):
    crlf = _registry_text(workdir).replace("\n", "\r\n")
    (workdir / "regions" / "_registry.yml").write_bytes(crlf.encode("utf-8"))
    assert script.main(_args(workdir)) == 0
    raw = (workdir / "regions" / "_registry.yml").read_bytes()
    assert raw.startswith(crlf.encode("utf-8"))
    assert b"\n" not in raw.replace(b"\r\n", b"")
    assert parse_registry(yaml.safe_load(raw.decode("utf-8"))).regions[-1].slug == "united-states"
