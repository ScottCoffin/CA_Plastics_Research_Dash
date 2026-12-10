from __future__ import annotations

import json
from pathlib import Path

from atlas.build.scope_modules import (
    build_module_payloads,
    build_us_funding_payload,
    encode,
    validate_payload,
)
from atlas.regions.registry import Predicate, Region
from scripts import build_scope_modules as command


def _item(
    section: str,
    index: int,
    *,
    status: str = "confirmed",
    url: str = "https://example.org/resource",
    extra: dict | None = None,
) -> dict:
    item = {
        "item_id": f"norway:{section}:{index}",
        "name": f"Resource {index}",
        "url": url,
        "kind": "dataset",
        "status": status,
        "note": "Public note",
    }
    if extra:
        item.update(extra)
    return item


def _sections(*, include_all: bool = True) -> list[dict]:
    ids = ["funding", "monitoring", "policy", "resources"] if include_all else ["monitoring"]
    return [
        {
            "id": section_id,
            "title": section_id.title(),
            "items": [_item(section_id, index)],
        }
        for index, section_id in enumerate(ids)
    ]


def _scope(**overrides) -> dict:
    return {
        "slug": "norway",
        "name": "Norway",
        "kind": "country",
        "generated_at": "2026-11-26T01:15:33Z",
        **overrides,
    }


def _region(slug: str = "norway", name: str = "Norway") -> Region:
    return Region(slug, name, "A", None, "active", Predicate(country_codes=("NO",)))


def _write_config(root: Path, slug: str = "norway", name: str = "Norway") -> None:
    section_ids = [
        "funding",
        "monitoring",
        "policy",
        "research_networks",
        "local_terms",
        "geography",
    ]
    section_text = []
    for section_id in section_ids:
        items = [
            {
                "name": "Placeholder",
                "url": "",
                "kind": "dataset",
                "status": "to_confirm",
                "note": "Awaiting confirmation",
            }
        ]
        if section_id == "monitoring":
            items = [
                {
                    "name": "Confirmed source",
                    "url": "https://example.org/source",
                    "kind": "dataset",
                    "status": "confirmed",
                    "note": "Curated source",
                }
            ]
        section_text.append(
            "  - id: "
            + section_id
            + "\n    title: "
            + section_id.title()
            + "\n    summary: Summary\n    needs: Needed\n    items: "
            + (json.dumps(items, ensure_ascii=False) if items else "[]")
        )
    config = (
        "schema_version: 1\n"
        f"slug: {slug}\n"
        f"name: {name}\n"
        'iso: "NO"\n'
        "tier: A\n"
        "languages: [en]\n"
        "local_search_terms: []\n"
        "sections:\n" + "\n".join(section_text) + "\n"
    )
    path = root / "regions" / slug / "region.yml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(config, encoding="utf-8")


def _prepare_cli(monkeypatch, tmp_path: Path, regions: list[Region] | None = None) -> None:
    monkeypatch.setattr(command, "ROOT", tmp_path)
    monkeypatch.setattr(command, "eligible_regions", lambda root: regions or [_region()])
    countries = tmp_path / "site" / "data" / "global" / "countries.json"
    countries.parent.mkdir(parents=True)
    countries.write_text(json.dumps({"generated_at": "2025-06-07T08:09:10Z"}), encoding="utf-8")
    _write_config(tmp_path)
    awards_path = tmp_path / "site" / "data" / "global" / "funding_awards.json"
    awards_path.parent.mkdir(parents=True, exist_ok=True)
    awards_path.write_text(json.dumps(_awards()), encoding="utf-8")


def _awards() -> dict:
    common = {
        "record_type": "award",
        "source": "nih_reporter",
        "funder": "NIH",
        "program": "Research",
        "recipient": "Public University",
        "recipient_country": "US",
        "recipient_state": "CA",
        "recipient_county": None,
        "org_ror": None,
        "institution_type": "university",
        "start": "2025-01-01",
        "end": None,
        "fiscal_year": 2025,
        "amount": 123.0,
        "currency": "USD",
        "amount_basis": "reported amount",
        "funder_chain": [],
        "url": "https://example.org/award",
        "plastic_related": True,
        "domain_tags": [],
        "scope_basis": "recipient",
        "geography_basis": "recipient_country",
        "source_ids": ["nih-awards"],
    }
    return {
        "schema_version": "funding-awards-v1",
        "generated_at": "2026-12-09T08:10:00Z",
        "rows": [
            {**common, "id": "award-b", "title": "Older award", "fiscal_year": 2023},
            {**common, "id": "award-non-us", "title": "Outside US", "recipient_country": "CA"},
            {**common, "id": "award-non-plastic", "title": "Not related", "plastic_related": False},
            {**common, "id": "award-a", "title": "Newer award"},
        ],
        "sources": {
            "nih_reporter": {
                "source_id": "nih-awards",
                "name": "NIH RePORTER",
                "url": "https://reporter.nih.gov/",
                "checked_date": "2026-12-08",
                "citation": "NIH award search",
                "query_basis": "plastics",
            }
        },
    }


def test_builds_all_four_modules_from_confirmed_items_only() -> None:
    sections = _sections()
    sections[0]["items"].extend(
        [
            _item("funding", 10, status="to_confirm"),
            _item("funding", 11, status="not_relevant"),
            _item("funding", 12, url=""),
        ]
    )

    payloads = build_module_payloads(sections, _scope())

    assert set(payloads) == {"monitoring", "funding", "policy", "resources"}
    funding = payloads["funding"]
    assert len(funding["items"]) == 1
    assert funding["items"][0] == {
        "id": "norway:funding:0",
        "title": "Resource 0",
        "url": "https://example.org/resource",
        "kind": "dataset",
        "note": "Public note",
        "jurisdiction": "Norway",
        "source_ids": ["region-yml:norway"],
    }
    assert funding["provenance"] == [
        {
            "source_id": "region-yml:norway",
            "name": "Confirmed by a local ambassador (regions/norway/region.yml)",
            "url": None,
            "checked_at": None,
            "basis": "curated",
            "citation": None,
        }
    ]
    assert funding["privacy"] == {"public_only": True, "contains_personal_data": False}
    assert validate_payload(funding) == []


def test_empty_module_is_omitted_and_unmapped_sections_are_ignored() -> None:
    sections = _sections(include_all=False)
    sections[0]["items"] = [
        _item("monitoring", 1, status="to_confirm"),
        _item("monitoring", 2, url=""),
    ]
    sections.append({"id": "research_networks", "items": [_item("research_networks", 3)]})

    assert build_module_payloads(sections, _scope()) == {}


def test_http_urls_and_person_keys_are_rejected() -> None:
    payload = build_module_payloads(
        [{"id": "monitoring", "items": [_item("monitoring", 0, url="http://example.org")]}],
        _scope(),
    )["monitoring"]
    assert any("HTTP URLs are forbidden" in problem for problem in validate_payload(payload))

    payload["items"][0]["email"] = "person@example.org"
    problems = validate_payload(payload)
    assert any("unexpected keys" in problem for problem in problems)
    assert any("person-level key" in problem for problem in problems)


def test_payload_rejects_keys_outside_allow_lists() -> None:
    payload = build_module_payloads(_sections(include_all=False), _scope())["monitoring"]
    payload["unexpected"] = "value"
    assert any("unexpected keys" in problem for problem in validate_payload(payload))


def test_us_funding_maps_only_plastic_us_awards_and_orders_deterministically() -> None:
    payload = build_us_funding_payload(_awards())

    assert payload is not None
    assert payload["scope"] == {"slug": "united-states", "name": "United States", "kind": "country"}
    assert payload["generated_at"] == "2026-12-09T08:10:00Z"
    assert [item["id"] for item in payload["items"]] == ["award-a", "award-b"]
    assert payload["items"][0]["amount"] == 123.0
    assert payload["items"][0]["amount_basis"] == "reported amount"
    assert payload["items"][0]["source_ids"] == ["nih-awards"]
    assert payload["provenance"] == [
        {
            "source_id": "nih-awards",
            "name": "NIH RePORTER",
            "url": "https://reporter.nih.gov/",
            "checked_at": "2026-12-08",
            "basis": "award",
            "citation": "NIH award search",
        }
    ]
    assert validate_payload(payload) == []


def test_funding_award_email_is_rejected_and_non_https_url_is_nulled() -> None:
    awards = _awards()
    awards["rows"][0]["title"] = "Contact awards@example.org"
    awards["rows"][3]["url"] = "http://example.org/award"
    payload = build_us_funding_payload(awards)

    assert payload is not None
    assert [item["id"] for item in payload["items"]] == ["award-a"]
    assert payload["items"][0]["url"] is None
    assert validate_payload(payload) == []
    payload["items"][0]["title"] = "Contact awards@example.org"
    assert any("email-like text" in problem for problem in validate_payload(payload))


def test_encoding_is_deterministic_utf8_lf_and_trailing_newline() -> None:
    payload = build_module_payloads(_sections(), _scope())["resources"]
    first = encode(payload)
    second = encode(dict(reversed(list(payload.items()))))
    assert first == second
    assert first.endswith("\n")
    assert "\r\n" not in first
    assert "é" not in first  # ensure_ascii=False is exercised below with a Unicode item
    payload["items"][0]["title"] = "Måling"
    assert "Måling" in encode(payload)


def test_cli_reads_generated_at_from_countries_json(monkeypatch, tmp_path: Path) -> None:
    _prepare_cli(monkeypatch, tmp_path)
    assert command.main(["--slug", "norway"]) == 0
    path = tmp_path / "site" / "data" / "norway" / "modules" / "monitoring.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["generated_at"] == "2025-06-07T08:09:10Z"


def test_cli_removes_stale_module_file(monkeypatch, tmp_path: Path) -> None:
    _prepare_cli(monkeypatch, tmp_path)
    modules = tmp_path / "site" / "data" / "norway" / "modules"
    modules.mkdir(parents=True)
    (modules / "funding.json").write_text("stale", encoding="utf-8")

    assert command.main(["--slug", "norway"]) == 0
    assert not (modules / "funding.json").exists()


def test_check_passes_after_write_and_fails_after_manual_edit(monkeypatch, tmp_path: Path) -> None:
    _prepare_cli(monkeypatch, tmp_path)
    assert command.main(["--slug", "norway"]) == 0
    assert command.main(["--slug", "norway", "--check"]) == 0

    path = tmp_path / "site" / "data" / "norway" / "modules" / "monitoring.json"
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert command.main(["--slug", "norway", "--check"]) == 1


def test_cli_builds_us_funding_and_check_detects_drift(monkeypatch, tmp_path: Path) -> None:
    _prepare_cli(monkeypatch, tmp_path)
    assert command.main([]) == 0
    path = tmp_path / "site" / "data" / "united-states" / "modules" / "funding.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert len(payload["items"]) == 2
    assert command.main(["--check"]) == 0
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert command.main(["--check"]) == 1


def test_cli_removes_us_funding_file_when_result_is_empty(monkeypatch, tmp_path: Path) -> None:
    _prepare_cli(monkeypatch, tmp_path)
    awards_path = tmp_path / "site" / "data" / "global" / "funding_awards.json"
    awards = _awards()
    awards["rows"] = []
    awards_path.write_text(json.dumps(awards), encoding="utf-8")
    modules = tmp_path / "site" / "data" / "united-states" / "modules"
    modules.mkdir(parents=True)
    (modules / "funding.json").write_text("stale", encoding="utf-8")

    assert command.main([]) == 0
    assert not (modules / "funding.json").exists()


def test_california_is_skipped(monkeypatch, tmp_path: Path) -> None:
    _prepare_cli(monkeypatch, tmp_path, [_region("california", "California"), _region()])
    _write_config(tmp_path, "california", "California")

    assert command.main(["--slug", "california"]) == 0
    assert not (tmp_path / "site" / "data" / "california" / "modules").exists()


def test_current_repo_has_zero_non_california_module_payloads() -> None:
    generated_at = command._read_generated_at(command.ROOT)
    regions = command._regions_with_configs(command.ROOT, None)
    payloads = {
        region.slug: command._expected_for_region(command.ROOT, region, generated_at)
        for region in regions
    }
    assert payloads
    assert all(not module_payloads for module_payloads in payloads.values())
