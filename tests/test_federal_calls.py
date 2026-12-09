from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import yaml

from atlas.ingest.grants import federal_calls
from scripts import build_federal_calls

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/funding_global"


def _inputs():
    return build_federal_calls._fixtures(FIXTURES)


def _build(previous=None):
    query_config = yaml.safe_load((ROOT / "config/queries.yml").read_text(encoding="utf-8"))
    inputs = _inputs()
    return federal_calls.build_calls(
        search_payloads=inputs[0],
        detail_payloads=inputs[1],
        epa_html=inputs[2],
        serdp_pages=inputs[3],
        query_config=query_config,
        generated_at="2026-12-09T18:00:00Z",
        previous=previous,
    )


def test_parses_each_captured_source_and_keeps_epa_canary():
    inputs = _inputs()
    summaries = federal_calls.parse_search2(inputs[0][0])
    assert summaries and all(item["status"] in {"posted", "forecasted"} for item in summaries)
    assert all(item["open_date"] is None or len(item["open_date"]) == 10 for item in summaries)
    detail = federal_calls.parse_opportunity(inputs[1]["364344"])
    assert detail["url"] == "https://www.grants.gov/search-results-detail/364344"
    assert "nanoplastics" in detail["synopsis"].casefold()
    assert detail["close_date"] == "2027-02-03"
    assert detail["award_ceiling"] == 3166667
    assert detail["estimated_total"] == 9500001
    epa = federal_calls.parse_epa_page(inputs[2])
    target = next(item for item in epa if item["number"] == "EPA-OA-OASES-26-11")
    assert "nanoplastics" in target["title"].casefold()
    assert target["open_date"] == "2026-12-04"
    assert target["close_date"] == "2027-02-03"
    assert federal_calls.parse_serdp_sitemap(
        (FIXTURES / "serdp_sitemap_contentsitemap1.xml").read_text(encoding="utf-8")
    )
    serdp = federal_calls.parse_serdp_solicitation(inputs[3][0][1])
    assert (
        serdp["title"]
        == "Improved Understanding of Concrete and Asphalt Impacted by Historical Releases of AFFF"
    )
    assert serdp["objective"].startswith("The objective of this Statement of Need")

    payload, dropped = _build()
    calls = payload["calls"]
    assert any(
        call["number"] == "EPA-OA-OASES-26-11" and call["source"] == "grants_gov" for call in calls
    )
    # The EPA page lists the same call; it is kept once, as the Grants.gov record.
    assert [call["number"] for call in calls].count("EPA-OA-OASES-26-11") == 1
    dropped_titles = {item["title"] for item in dropped}
    assert "Ocean Drilling Program" in dropped_titles
    assert "Recovery and Recycling of Critical Minerals from Waste Materials" in dropped_titles


def test_canary_passes_fixture_and_fails_when_epa_call_is_removed():
    payload, _ = _build()
    canaries = yaml.safe_load((ROOT / "config/funding_canaries.yml").read_text(encoding="utf-8"))[
        "canaries"
    ]
    today = date(2026, 12, 9)
    assert federal_calls.check_canaries(payload["calls"], canaries, today) == []
    no_epa = [call for call in payload["calls"] if call.get("number") != "EPA-OA-OASES-26-11"]
    missing = federal_calls.check_canaries(no_epa, canaries, today)
    assert [item["id"] for item in missing] == ["epa-mnp-drinking-water"]
    assert federal_calls.check_canaries([], [dict(canaries[0], status="inactive")], today) == []
    assert federal_calls.check_canaries([], [dict(canaries[0], until="2026-12-08")], today) == []


def test_output_is_deterministic_and_preserves_first_seen():
    payload, _ = _build()
    first = federal_calls.encode_payload(payload)
    second = federal_calls.encode_payload(payload)
    assert first == second
    assert first.endswith(b"\n")

    previous = json.loads(first.decode("utf-8"))
    previous["calls"][0]["first_seen"] = "2025-01-02"
    next_payload, _ = _build(previous)
    original = next(c for c in payload["calls"] if c["id"] == previous["calls"][0]["id"])
    updated = next(c for c in next_payload["calls"] if c["id"] == original["id"])
    assert updated["first_seen"] == "2025-01-02"


def test_fixture_cli_does_not_use_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network access during fixture replay")

    monkeypatch.setattr("urllib.request.urlopen", fail)
    written = []
    monkeypatch.setattr(
        build_federal_calls, "write_payload", lambda payload, path: written.append((payload, path))
    )
    assert (
        build_federal_calls.main(
            ["--fixtures", str(FIXTURES), "--out", "unused.json", "--today", "2026-12-09"]
        )
        == 0
    )
    assert written[0][0]["schema"] == "funding-calls-v1"
