"""Official register suggestions (GRP-ENRICH slices 3-4): IRS EO BMF, CCEW and ACNC.

Tests are offline. They write small EO BMF, CCEW and ACNC style fixtures into tmp_path and replace
the network fetch with a fake. The one test that reads the committed output also reads the local
raw cache when it exists (CI has none, so it checks the structure only). No py launcher is called.
"""

from __future__ import annotations

import csv
import importlib.util
import io
import json
import zipfile
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from atlas.groups.schema import load_taxonomy

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_group_register_suggestions.py"
TODAY = "2026-11-26"
TODAY_YEAR = 2026
HEADER = [
    "EIN", "NAME", "ICO", "STREET", "CITY", "STATE", "ZIP", "GROUP", "SUBSECTION", "AFFILIATION",
    "CLASSIFICATION", "RULING", "DEDUCTIBILITY", "FOUNDATION", "ACTIVITY", "ORGANIZATION",
    "STATUS", "TAX_PERIOD", "ASSET_CD", "INCOME_CD", "FILING_REQ_CD", "PF_FILING_REQ_CD",
    "ACCT_PD", "ASSET_AMT", "INCOME_AMT", "REVENUE_AMT", "NTEE_CD", "SORT_NAME",
]  # fmt: skip
ACNC_HEADER = [
    "ABN", "Charity_Legal_Name", "Other_Organisation_Names", "Town_City", "State",
    "Registration_Date", "Country",
]  # fmt: skip


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_group_register_suggestions", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bgr = _load()


def _rec(gid: str, name: str, country: str = "US", alt: list[str] | None = None) -> dict[str, Any]:
    return {"group_id": gid, "name": name, "country": country, "name_alt": alt or [], "url": None}


def _irs(
    ein: str,
    name: str,
    state: str = "CA",
    city: str = "SAN FRANCISCO",
    ruling: str = "199912",
    ntee: str = "C20",
) -> dict[str, str]:
    row = {column: "" for column in HEADER}
    row.update(
        EIN=ein, NAME=name, CITY=city, STATE=state, RULING=ruling, NTEE_CD=ntee,
        SORT_NAME=name.lower(),
    )  # fmt: skip
    return row


def _ccew(
    number: int,
    name: str,
    org: int | None = None,
    status: str = "Registered",
    linked: int = 0,
    registered: str | None = "1990-04-01T00:00:00",
) -> dict[str, Any]:
    """One CCEW public extract record with the fields the builder reads (other fields omitted)."""
    return {
        "organisation_number": number * 10 if org is None else org,
        "registered_charity_number": number,
        "linked_charity_number": linked,
        "charity_name": name,
        "charity_registration_status": status,
        "date_of_registration": registered,
        "charity_contact_address1": "1 Example Road",
    }


def _acnc(abn: str, name: str, town: str = "Dubbo", state: str = "NSW", date: str = "11/10/2023"):
    return {
        "ABN": abn, "Charity_Legal_Name": name, "Other_Organisation_Names": "Old Name",
        "Town_City": town, "State": state, "Registration_Date": date, "Country": "Australia",
    }  # fmt: skip


def _write_snapshot(snapshot: Path, rows: list[dict[str, str]], complete: bool = True) -> Path:
    """Write rows into eo_ca.csv under snapshot (optionally with the completion marker)."""
    snapshot.mkdir(parents=True, exist_ok=True)
    with (snapshot / "eo_ca.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)
    if complete:
        (snapshot / bgr.COMPLETE_MARKER).write_text("eo_ca.csv\n", encoding="utf-8")
    return snapshot


def _write_ccew_snapshot(snapshot: Path, records: list[dict[str, Any]]) -> Path:
    snapshot.mkdir(parents=True, exist_ok=True)
    body = json.dumps(records, indent=1).encode("utf-8-sig")
    with zipfile.ZipFile(snapshot / bgr.CCEW_FILE, "w") as archive:
        archive.writestr(bgr.CCEW_MEMBER, body)
    (snapshot / bgr.COMPLETE_MARKER).write_text(bgr.CCEW_FILE + "\n", encoding="utf-8")
    return snapshot


def _write_acnc_snapshot(snapshot: Path, rows: list[dict[str, str]]) -> Path:
    snapshot.mkdir(parents=True, exist_ok=True)
    with (snapshot / bgr.ACNC_FILE).open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=ACNC_HEADER, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    (snapshot / bgr.COMPLETE_MARKER).write_text(bgr.ACNC_FILE + "\n", encoding="utf-8")
    return snapshot


def _snapshots(base: Path, day: str) -> dict[str, Path]:
    """Complete snapshots of all three registers under base (folders ccew/ and acnc/ and raw/)."""
    return {
        "irs": base / "raw" / day,
        "ccew": base / "ccew" / day,
        "acnc": base / "acnc" / day,
    }


def _match(records: list[dict[str, Any]], rows: list[dict[str, str]]) -> dict[str, Any]:
    groups, _ = bgr.match_groups(records, rows, TODAY_YEAR)
    return groups


def _doc(groups: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": bgr.SCHEMA,
        "source": bgr.SOURCE,
        "retrieved_at": TODAY,
        "attributions": bgr.ATTRIBUTIONS,
        "groups": groups,
    }


def test_exact_match_after_normalisation_reports_register_fields():
    recs = [_rec("cg_green", "Green Coalition Inc.")]
    rows = [_irs("123456789", "GREEN COALITION INC", ruling="199912", ntee="C01")]
    groups = _match(recs, rows)
    assert groups == {
        "cg_green": {
            "register": "irs_eo_bmf",
            "ein": "123456789",
            "registered_name": "GREEN COALITION INC",
            "city": "SAN FRANCISCO",
            "state": "CA",
            "ruling_year": 1999,
            "ntee_code": "C01",
            "ntee_major": "C",
            "sector_hint": "ngo_civil_society",
            "activity_hints": ["advocacy_campaigning"],
        }
    }


def test_ampersand_reads_as_and_and_foundation_is_kept():
    recs = [_rec("cg_pp", "Paper & Plastics Foundation"), _rec("cg_other", "Paper Plastics")]
    rows = [_irs("111111111", "PAPER AND PLASTICS FOUNDATION", ntee="T22")]
    groups = _match(recs, rows)
    assert set(groups) == {"cg_pp"}
    assert groups["cg_pp"]["sector_hint"] == "foundation"


def test_group_with_two_eins_is_dropped_and_counted():
    recs = [_rec("cg_dup", "Green Alliance")]
    rows = [_irs("111111111", "GREEN ALLIANCE"), _irs("222222222", "GREEN ALLIANCE", state="NY")]
    groups, stats = bgr.match_groups(recs, rows, TODAY_YEAR)
    assert groups == {}
    assert stats["ambiguous_group"] == 1


def test_ein_matching_two_groups_is_dropped_for_both_groups():
    recs = [_rec("cg_a", "Clean Shore"), _rec("cg_b", "Clean Shore.")]
    rows = [_irs("333333333", "CLEAN SHORE")]
    groups, stats = bgr.match_groups(recs, rows, TODAY_YEAR)
    assert groups == {}
    assert stats["ambiguous_id"] == 2


def test_non_us_roster_records_are_ignored():
    recs = [_rec("cg_gb", "Green Coalition", country="GB"), _rec("cg_af", "Green Coalition", "AF")]
    rows = [_irs("123456789", "GREEN COALITION")]
    assert _match(recs, rows) == {}


def test_alternate_names_are_not_used():
    recs = [_rec("cg_alt", "Plastic Free Town", alt=["Green Coalition"])]
    rows = [_irs("123456789", "GREEN COALITION")]
    assert _match(recs, rows) == {}


def test_rows_without_a_valid_ein_or_with_a_missing_ntee_still_match_safely():
    recs = [_rec("cg_bad", "Bad EIN Org"), _rec("cg_none", "No Code Org")]
    rows = [_irs("12-3", "BAD EIN ORG"), _irs("444444444", "NO CODE ORG", ntee="")]
    groups = _match(recs, rows)
    assert set(groups) == {"cg_none"}
    entry = groups["cg_none"]
    assert entry["ntee_code"] is None and entry["ntee_major"] is None
    assert entry["sector_hint"] is None and entry["activity_hints"] == []


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("C27", ("ngo_civil_society", ("waste_management_recycling",))),
        ("C60", ("ngo_civil_society", ("education_awareness",))),
        ("C01", ("ngo_civil_society", ("advocacy_campaigning",))),
        ("C05", ("ngo_civil_society", ("research_monitoring",))),
        ("C270", ("ngo_civil_society", ("waste_management_recycling",))),
        ("C30", ("ngo_civil_society", ())),
        ("C32", ("ngo_civil_society", ())),
        ("C34", ("ngo_civil_society", ())),
        ("C36", ("ngo_civil_society", ())),
        ("C99", ("ngo_civil_society", ())),
        ("B40", ("academia_research", ())),
        ("B50", ("academia_research", ())),
        ("B12", (None, ())),
        ("T22", ("foundation", ())),
        ("A23", (None, ())),
        (None, (None, ())),
    ],
)
def test_ntee_mapping_table(code, expected):
    assert bgr.ntee_hints(code) == expected


def test_hints_come_only_from_the_vocabulary():
    taxonomy = load_taxonomy()
    sectors = set(taxonomy["sector"])
    activities = set(taxonomy["primary_activities"])
    assert set(bgr.NTEE_MAJOR_SECTOR.values()) <= sectors
    assert {"academia_research"} <= sectors
    assert {hint for hints in bgr.NTEE_ACTIVITY.values() for hint in hints} <= activities
    assert bgr.SECTORS == sectors and bgr.ACTIVITIES == activities


def test_ruling_year_is_read_from_yyyymm_and_rejects_implausible_values():
    assert bgr._ruling_year("199912", TODAY_YEAR) == 1999
    assert bgr._ruling_year("000000", TODAY_YEAR) is None
    assert bgr._ruling_year("299912", TODAY_YEAR) is None
    assert bgr._ruling_year("", TODAY_YEAR) is None


def _valid_doc(**item_overrides: Any) -> dict[str, Any]:
    item = {
        "register": "irs_eo_bmf",
        "ein": "123456789",
        "registered_name": "GREEN COALITION INC",
        "city": "SAN FRANCISCO",
        "state": "CA",
        "ruling_year": 1999,
        "ntee_code": "C01",
        "ntee_major": "C",
        "sector_hint": "ngo_civil_society",
        "activity_hints": ["advocacy_campaigning"],
    }
    item.update(item_overrides)
    return _doc({"cg_green": item})


def test_validate_accepts_a_good_document():
    assert bgr.validate(_valid_doc(), {"cg_green"}, TODAY_YEAR) == []


@pytest.mark.parametrize(
    "override",
    [
        {"ein": "12345"},
        {"sector_hint": "not_a_sector"},
        {"activity_hints": ["not_an_activity"]},
        {"activity_hints": ["advocacy_campaigning", "advocacy_campaigning"]},
        {"ntee_major": "T"},
        {"state": "California"},
        {"ruling_year": 3000},
        {"register": "other"},
    ],
)
def test_validate_rejects_bad_items(override):
    errors = bgr.validate(_valid_doc(**override), {"cg_green"}, TODAY_YEAR)
    assert errors


def test_validate_rejects_unknown_roster_id_and_bad_schema():
    doc = _valid_doc()
    errors = bgr.validate(doc, {"cg_other"}, TODAY_YEAR)
    assert any("not a roster group_id" in e for e in errors)
    doc["schema"] = "cg-suggestions-v1"
    assert any("schema must be" in e for e in bgr.validate(doc, {"cg_green"}, TODAY_YEAR))


def test_validate_requires_the_attributions_block():
    doc = _valid_doc()
    del doc["attributions"]
    assert any("attributions" in e for e in bgr.validate(doc, {"cg_green"}, TODAY_YEAR))


def test_output_is_deterministic_and_order_independent():
    recs = [_rec("cg_a", "Alpha Org"), _rec("cg_b", "Beta Org")]
    rows = [_irs("111111111", "ALPHA ORG", ntee="C27"), _irs("222222222", "BETA ORG", ntee="B40")]
    first, _ = bgr.render(recs, rows, None, TODAY)
    second, _ = bgr.render(list(reversed(recs)), list(reversed(rows)), None, TODAY)
    assert bgr.to_bytes(first) == bgr.to_bytes(second)
    assert bgr.to_bytes(first).endswith(b"}\n")


def test_retrieved_at_is_kept_when_groups_unchanged_and_moves_when_they_change():
    recs = [_rec("cg_a", "Alpha Org")]
    rows = [_irs("111111111", "ALPHA ORG")]
    committed, _ = bgr.render(recs, rows, None, "2026-11-01")
    assert committed["retrieved_at"] == "2026-11-01"
    same, _ = bgr.render(recs, rows, committed, TODAY)
    assert same["retrieved_at"] == "2026-11-01"
    changed, _ = bgr.render(recs, [], committed, TODAY)
    assert changed["retrieved_at"] == TODAY
    assert changed["groups"] == {}


# --- CCEW (England and Wales) -------------------------------------------------------------------


def _ccew_groups(records: list[dict[str, Any]], roster: list[dict[str, Any]]) -> dict[str, Any]:
    groups, _ = bgr.match_ccew(roster, records, TODAY_YEAR)
    return groups


def test_ccew_match_reports_charity_fields_and_omits_town():
    roster = [_rec("cg_gb", "Green Coalition", country="GB")]
    records = [_ccew(200027, "GREEN COALITION", org=5, registered="1962-05-17T00:00:00")]
    assert _ccew_groups(records, roster) == {
        "cg_gb": {
            "register": "ccew",
            "registered_name": "GREEN COALITION",
            "charity_number": "200027",
            "organisation_number": "5",
            "registered_year": 1962,
        }
    }


def test_ccew_registered_year_is_omitted_when_unknown():
    roster = [_rec("cg_gb", "Green Coalition", country="GB")]
    records = [_ccew(200027, "GREEN COALITION", registered=None)]
    entry = _ccew_groups(records, roster)["cg_gb"]
    assert "registered_year" not in entry and "town" not in entry


def test_ccew_removed_linked_and_unnumbered_charities_are_excluded():
    roster = [
        _rec("cg_removed", "Old Trust", country="GB"),
        _rec("cg_linked", "Branch Trust", country="GB"),
        _rec("cg_noorg", "No Org Trust", country="GB"),
        _rec("cg_ok", "Good Trust", country="GB"),
    ]
    records = [
        _ccew(100001, "OLD TRUST", status="Removed"),
        _ccew(100002, "BRANCH TRUST", linked=3),
        _ccew(100003, "NO ORG TRUST", org=None),
        _ccew(100004, "GOOD TRUST"),
    ]
    records[2]["organisation_number"] = None
    assert set(_ccew_groups(records, roster)) == {"cg_ok"}


def test_ccew_charity_number_must_be_six_to_eight_digits():
    roster = [_rec("cg_short", "Tiny Trust", country="GB")]
    records = [_ccew(12345, "TINY TRUST")]
    assert _ccew_groups(records, roster) == {}


def test_ccew_ampersand_and_exact_name_matching():
    roster = [_rec("cg_pp", "Paper & Plastics Trust", country="GB")]
    records = [_ccew(200100, "PAPER AND PLASTICS TRUST"), _ccew(200101, "PAPER PLASTICS TRUST")]
    assert set(_ccew_groups(records, roster)) == {"cg_pp"}


def test_ccew_two_charities_for_one_group_is_dropped_and_counted():
    roster = [_rec("cg_dup", "Green Alliance", country="GB")]
    records = [_ccew(200200, "GREEN ALLIANCE"), _ccew(200201, "GREEN ALLIANCE")]
    groups, stats = bgr.match_ccew(roster, records, TODAY_YEAR)
    assert groups == {}
    assert stats["ambiguous_group"] == 1


def test_ccew_one_charity_for_two_groups_is_dropped_for_both():
    roster = [_rec("cg_a", "Clean Shore", country="GB"), _rec("cg_b", "Clean Shore.", country="GB")]
    records = [_ccew(200300, "CLEAN SHORE")]
    groups, stats = bgr.match_ccew(roster, records, TODAY_YEAR)
    assert groups == {}
    assert stats["ambiguous_id"] == 2


def test_ccew_ignores_non_gb_roster_records():
    roster = [_rec("cg_us", "Green Coalition", country="US")]
    assert _ccew_groups([_ccew(200400, "GREEN COALITION")], roster) == {}


def test_ccew_rows_stream_from_the_zip_snapshot(tmp_path):
    records = [_ccew(200500, "STREAM TRUST"), _ccew(200501, "OTHER TRUST", status="Removed")]
    snapshot = _write_ccew_snapshot(tmp_path / "ccew" / "2026-11-26", records)
    assert list(bgr.iter_ccew_rows(snapshot)) == records


def test_json_array_reader_handles_items_split_across_chunks():
    items = [{"a": "x" * 30, "n": i} for i in range(20)]
    text = "[\n" + ",\n".join(json.dumps(item) for item in items) + "\n]\n"
    assert list(bgr.iter_json_array(io.StringIO(text), chunk=7)) == items
    assert list(bgr.iter_json_array(io.StringIO("[]"), chunk=3)) == []


def test_json_array_reader_rejects_truncated_and_non_array_input():
    with pytest.raises(bgr.RegisterError):
        list(bgr.iter_json_array(io.StringIO('{"not": "an array"}')))
    with pytest.raises(bgr.RegisterError):
        list(bgr.iter_json_array(io.StringIO('[{"a": 1}, {"b": ')))


# --- ACNC (Australia) ---------------------------------------------------------------------------


def _acnc_groups(rows: list[dict[str, str]], roster: list[dict[str, Any]]) -> dict[str, Any]:
    groups, _ = bgr.match_acnc(roster, rows, TODAY_YEAR)
    return groups


def test_acnc_match_reports_abn_year_town_and_state():
    roster = [_rec("cg_au", "Marradhali Aboriginal Corporation", country="AU")]
    rows = [_acnc("20613885410", "Marradhali Aboriginal Corporation")]
    assert _acnc_groups(rows, roster) == {
        "cg_au": {
            "register": "acnc",
            "registered_name": "Marradhali Aboriginal Corporation",
            "abn": "20613885410",
            "registered_year": 2023,
            "town": "Dubbo",
            "state": "NSW",
        }
    }


def test_acnc_unknown_fields_are_omitted():
    roster = [_rec("cg_au", "Quiet Charity", country="AU")]
    rows = [_acnc("20613885410", "QUIET CHARITY", town="", state="", date="")]
    entry = _acnc_groups(rows, roster)["cg_au"]
    assert set(entry) == {"register", "registered_name", "abn"}


def test_acnc_abn_must_be_eleven_digits():
    roster = [_rec("cg_short", "Short ABN", country="AU"), _rec("cg_ok", "Good ABN", country="AU")]
    rows = [_acnc("1234567890", "SHORT ABN"), _acnc("12345678901", "GOOD ABN")]
    assert set(_acnc_groups(rows, roster)) == {"cg_ok"}


def test_acnc_ampersand_and_ambiguity_drop_both_ways():
    roster = [_rec("cg_pp", "Paper & Plastics", country="AU")]
    rows = [_acnc("11111111111", "PAPER AND PLASTICS"), _acnc("22222222222", "PAPER AND PLASTICS")]
    groups, stats = bgr.match_acnc(roster, rows, TODAY_YEAR)
    assert groups == {}
    assert stats["ambiguous_group"] == 1
    roster2 = [
        _rec("cg_a", "Clean Shore", country="AU"),
        _rec("cg_b", "Clean Shore.", country="AU"),
    ]
    groups2, stats2 = bgr.match_acnc(roster2, [_acnc("33333333333", "CLEAN SHORE")], TODAY_YEAR)
    assert groups2 == {} and stats2["ambiguous_id"] == 2


def test_acnc_other_organisation_names_are_not_used():
    roster = [_rec("cg_alt", "Old Name", country="AU")]
    assert _acnc_groups([_acnc("44444444444", "NEW NAME")], roster) == {}


def test_acnc_snapshot_is_read_from_the_csv(tmp_path):
    rows = [_acnc("55555555555", "CSV CHARITY")]
    snapshot = _write_acnc_snapshot(tmp_path / "acnc" / "2026-11-26", rows)
    read = list(bgr.iter_acnc_rows(snapshot))
    assert read[0]["ABN"] == "55555555555" and read[0]["Charity_Legal_Name"] == "CSV CHARITY"


# --- Entry shapes, validation and attributions --------------------------------------------------


def test_contract_entry_shapes_and_attributions_are_written_by_render(tmp_path):
    roster = [
        _rec("cg_us", "Green Coalition"),
        _rec("cg_gb", "Green Trust", country="GB"),
        _rec("cg_au", "Green Charity", country="AU"),
    ]
    snaps = _snapshots(tmp_path, "2026-11-26")
    _write_snapshot(snaps["irs"], [_irs("123456789", "GREEN COALITION")])
    _write_ccew_snapshot(snaps["ccew"], [_ccew(200600, "GREEN TRUST")])
    _write_acnc_snapshot(snaps["acnc"], [_acnc("66666666666", "GREEN CHARITY")])
    doc, stats = bgr.build_doc(roster, snaps, None)
    assert set(doc["groups"]) == {"cg_us", "cg_gb", "cg_au"}
    assert doc["attributions"] == bgr.ATTRIBUTIONS
    assert set(bgr.ATTRIBUTIONS) == {"ccew", "acnc", "irs_eo_bmf"}
    assert bgr.validate(doc, {"cg_us", "cg_gb", "cg_au"}, TODAY_YEAR) == []
    assert stats["ccew_matched"] == 1 and stats["acnc_matched"] == 1 and stats["matched"] == 1
    assert doc["retrieved_at"] == "2026-11-26"


def test_retrieved_at_is_the_oldest_snapshot_date(tmp_path):
    roster = [_rec("cg_gb", "Green Trust", country="GB")]
    snaps = _snapshots(tmp_path, "2026-11-26")
    _write_snapshot(snaps["irs"], [])
    _write_ccew_snapshot(tmp_path / "ccew" / "2026-11-28", [_ccew(200601, "GREEN TRUST")])
    _write_acnc_snapshot(snaps["acnc"], [])
    snaps["ccew"] = tmp_path / "ccew" / "2026-11-28"
    doc, _ = bgr.build_doc(roster, snaps, None)
    assert doc["retrieved_at"] == "2026-11-26"


def test_ccew_and_acnc_entries_reject_unknown_fields_and_bad_ids():
    good_ccew = {
        "register": "ccew", "registered_name": "A Trust", "charity_number": "200700",
        "organisation_number": "7", "registered_year": 1990,
    }  # fmt: skip
    good_acnc = {
        "register": "acnc", "registered_name": "A Charity", "abn": "77777777777",
        "registered_year": 2010, "town": "Perth", "state": "WA",
    }  # fmt: skip
    ids = {"cg_gb", "cg_au"}
    doc = _doc({"cg_gb": good_ccew, "cg_au": good_acnc})
    assert bgr.validate(doc, ids, TODAY_YEAR) == []
    for bad in (
        {**good_ccew, "town": "Leeds"},
        {**good_ccew, "charity_number": "1234"},
        {**good_ccew, "organisation_number": "x7"},
        {**good_ccew, "registered_year": 3000},
    ):
        assert bgr.validate(_doc({"cg_gb": bad}), ids, TODAY_YEAR), bad
    for bad in (
        {**good_acnc, "abn": "1234"},
        {**good_acnc, "sector_hint": "foundation"},
        {**good_acnc, "registered_name": ""},
    ):
        assert bgr.validate(_doc({"cg_au": bad}), ids, TODAY_YEAR), bad


def test_check_passes_without_cache_and_fails_on_bad_file(tmp_path, monkeypatch):
    out = _point_paths(monkeypatch, tmp_path, [_rec("cg_a", "Example Org")])
    out.write_bytes(bgr.to_bytes(_doc({})))
    assert bgr.main(["--check"]) == 0
    bad = _doc({"cg_a": {"register": "irs_eo_bmf", "ein": "x"}})
    out.write_bytes(bgr.to_bytes(bad))
    assert bgr.main(["--check"]) == 1


def test_check_fails_when_the_committed_file_is_missing(tmp_path, monkeypatch):
    _point_paths(monkeypatch, tmp_path, [_rec("cg_a", "Example Org")])
    assert bgr.main(["--check"]) == 1


def _point_paths(monkeypatch, tmp_path: Path, records: list[dict[str, Any]]) -> Path:
    roster = tmp_path / "roster.json"
    roster.write_text(json.dumps({"records": records}), encoding="utf-8")
    out = tmp_path / "register_suggestions.json"
    monkeypatch.setattr(bgr, "ROSTER_PATH", roster)
    monkeypatch.setattr(bgr, "OUTPUT_PATH", out)
    monkeypatch.setattr(bgr, "RAW_DIR", tmp_path / "no_cache")
    monkeypatch.setattr(bgr, "CCEW_RAW_DIR", tmp_path / "no_ccew")
    monkeypatch.setattr(bgr, "ACNC_RAW_DIR", tmp_path / "no_acnc")
    return out


def test_check_rebuilds_from_complete_caches_and_detects_drift(tmp_path, monkeypatch):
    records = [_rec("cg_green", "Green Coalition")]
    rows = [_irs("123456789", "GREEN COALITION", ntee="C27")]
    out = _point_paths(monkeypatch, tmp_path, records)
    snaps = _snapshots(tmp_path, "2026-11-20")
    monkeypatch.setattr(bgr, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(bgr, "CCEW_RAW_DIR", tmp_path / "ccew")
    monkeypatch.setattr(bgr, "ACNC_RAW_DIR", tmp_path / "acnc")
    _write_snapshot(snaps["irs"], rows)
    _write_ccew_snapshot(snaps["ccew"], [])
    _write_acnc_snapshot(snaps["acnc"], [])
    doc, _ = bgr.build_doc(records, snaps, None)
    out.write_bytes(bgr.to_bytes(doc))
    assert bgr.main(["--check"]) == 0
    out.write_bytes(bgr.to_bytes({**doc, "groups": {}}))
    assert bgr.main(["--check"]) == 1


def test_check_needs_all_three_registers_when_any_cache_exists(tmp_path, monkeypatch):
    records = [_rec("cg_green", "Green Coalition")]
    out = _point_paths(monkeypatch, tmp_path, records)
    out.write_bytes(bgr.to_bytes(_doc({})))
    monkeypatch.setattr(bgr, "RAW_DIR", tmp_path / "raw")
    _write_snapshot(tmp_path / "raw" / "2026-11-20", [])
    assert bgr.main(["--check"]) == 1


def test_offline_uses_the_newest_complete_snapshot_only(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    _write_snapshot(raw / "2026-11-01", [_irs("111111111", "OLD ORG")])
    _write_snapshot(raw / "2026-11-30", [_irs("222222222", "NEW ORG")], complete=False)
    assert bgr.latest_snapshot(raw).name == "2026-11-01"
    _write_snapshot(raw / "2026-11-15", [_irs("333333333", "MID ORG")])
    assert bgr.latest_snapshot(raw).name == "2026-11-15"
    assert bgr.latest_snapshot(tmp_path / "absent") is None


def test_offline_without_a_snapshot_stops_with_exit_2(tmp_path, monkeypatch):
    _point_paths(monkeypatch, tmp_path, [_rec("cg_a", "Example Org")])
    assert bgr.main(["--offline"]) == 2


def test_offline_stops_when_one_register_has_no_snapshot(tmp_path, monkeypatch):
    _point_paths(monkeypatch, tmp_path, [_rec("cg_a", "Example Org")])
    monkeypatch.setattr(bgr, "RAW_DIR", tmp_path / "raw")
    _write_snapshot(tmp_path / "raw" / "2026-11-20", [])
    assert bgr.main(["--offline"]) == 2


def test_committed_output_checks_offline():
    """Structure always; the rebuild too when the local raw cache exists (CI has none)."""
    assert bgr.main(["--check", "--offline"]) == 0


def test_discover_state_files_excludes_regions_and_needs_fifty():
    names = [f"eo_{code}.csv" for code in ("ca", "ny", "tx")] + ["eo1.csv"]
    html = "".join(f'href="/pub/irs-soi/{n}"' for n in names).encode()
    with pytest.raises(bgr.RegisterError):
        bgr.discover_state_files(html)  # fewer than 50 state files
    many = [f"eo_{a}{b}.csv" for a in "abcdefghij" for b in "abcde"]
    html_many = "".join(f'href="/pub/irs-soi/{n}"' for n in many + ["eo1.csv"]).encode()
    found = bgr.discover_state_files(html_many)
    assert len(found) == 50 and "eo1.csv" not in found


def test_download_is_paced_skips_cached_files_and_rejects_non_csv(tmp_path):
    calls: list[str] = []
    sleeps: list[float] = []

    def fake_fetch(url: str) -> bytes:
        calls.append(url)
        return b"EIN,NAME\n123456789,EXAMPLE\n"

    snapshot = tmp_path / "2026-11-26"
    bgr.download_snapshot(
        snapshot, ["eo_ca.csv", "eo_ny.csv"], fetch=fake_fetch, sleep=sleeps.append
    )
    assert calls == [bgr.FILE_URL + "eo_ca.csv", bgr.FILE_URL + "eo_ny.csv"]
    assert sleeps == [bgr.PAUSE, bgr.PAUSE]
    assert (snapshot / bgr.COMPLETE_MARKER).exists()

    calls.clear()
    bgr.download_snapshot(
        snapshot, ["eo_ca.csv", "eo_ny.csv"], fetch=fake_fetch, sleep=sleeps.append
    )
    assert calls == []

    def html_fetch(url: str) -> bytes:
        return b"<html>error</html>"

    with pytest.raises(bgr.RegisterError):
        bgr.download_snapshot(
            tmp_path / "bad", ["eo_ca.csv"], fetch=html_fetch, sleep=lambda s: None
        )
    assert not (tmp_path / "bad" / "eo_ca.csv").exists()


def _zip_bytes(records: list[dict[str, Any]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr(bgr.CCEW_MEMBER, json.dumps(records))
    return buf.getvalue()


def test_ccew_download_is_paced_stored_and_checked(tmp_path):
    calls: list[str] = []
    sleeps: list[float] = []
    payload = _zip_bytes([_ccew(200800, "FETCHED TRUST")])

    def fake_fetch(url: str) -> bytes:
        calls.append(url)
        return payload

    snapshot = bgr.fetch_ccew(
        tmp_path / "ccew" / "2026-11-28", fetch=fake_fetch, sleep=sleeps.append
    )
    assert calls == [bgr.CCEW_URL] and sleeps == [bgr.PAUSE]
    assert (snapshot / bgr.CCEW_FILE).read_bytes() == payload
    assert (snapshot / bgr.COMPLETE_MARKER).exists()
    bgr.fetch_ccew(snapshot, fetch=fake_fetch, sleep=sleeps.append)  # cached: no request
    assert len(calls) == 1

    with pytest.raises(bgr.RegisterError):
        bgr.fetch_ccew(tmp_path / "bad", fetch=lambda url: b"<html>", sleep=lambda s: None)
    assert not (tmp_path / "bad").exists()
    with pytest.raises(bgr.RegisterError):
        bgr.fetch_ccew(tmp_path / "bad2", fetch=lambda url: b"PK-not-a-zip", sleep=lambda s: None)
    assert not (tmp_path / "bad2").exists()


def test_acnc_download_is_paced_stored_and_checked(tmp_path):
    calls: list[str] = []
    sleeps: list[float] = []
    payload = (
        ",".join(ACNC_HEADER) + "\n" + ",".join(["88888888888", "FETCHED"] + [""] * 5)
    ).encode()

    def fake_fetch(url: str) -> bytes:
        calls.append(url)
        return payload

    snapshot = bgr.fetch_acnc(
        tmp_path / "acnc" / "2026-11-28", fetch=fake_fetch, sleep=sleeps.append
    )
    assert calls == [bgr.ACNC_URL] and sleeps == [bgr.PAUSE]
    assert (snapshot / bgr.ACNC_FILE).read_bytes() == payload
    assert (snapshot / bgr.COMPLETE_MARKER).exists()
    with pytest.raises(bgr.RegisterError):
        bgr.fetch_acnc(tmp_path / "bad", fetch=lambda url: b"<html>", sleep=lambda s: None)
    assert not (tmp_path / "bad").exists()
