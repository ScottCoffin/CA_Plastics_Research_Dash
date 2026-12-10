"""Tests for the S8.10 grants export: mapping, funder type, amount basis, aggregates, privacy."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.build import grants_export as ge
from atlas.ingest.grants.schema import GRANT_SCHEMA
from atlas.query import load_query_config

GENERATED = "2026-11-09T00:00:00Z"
SECRET = "SYNTHETIC SECRET ABSTRACT TEXT"


def _grant(**overrides: object) -> dict:
    base: dict = {
        "grant_key": "0000000000000001",
        "source": "nih_reporter",
        "source_award_id": "SYN-1",
        "title": "Synthetic microplastic study",
        "abstract": SECRET,
        "pi_names": ["Ada Lovelace", "Grace Hopper", "Alan Turing", "Extra Person"],
        "org": "Synthetic University",
        "org_ror": None,
        "org_state": "CA",
        "start": date(2024, 10, 1),
        "end": date(2026, 9, 30),
        "amount": 100000.456,
        "currency": "USD",
        "funder": "NIH",
        "program": "NIEHS",
        "funder_chain": ["NIH", "NIEHS"],
        "url": "https://example.test/award/1",
        "plastic_related": True,
        "domain_tags": ["air"],
        "ca_led": True,
        "ca_sampling_flag": None,
    }
    base.update(overrides)
    return base


def _synthetic_rows() -> list[dict]:
    return [
        _grant(),
        _grant(
            grant_key="0000000000000002",
            source="nsf_awards",
            source_award_id="SYN-2",
            org="Other Institute",
            org_state="NY",
            start=date(2024, 3, 1),
            amount=50000.0,
            funder="NSF",
            program="EnvE",
            funder_chain=["NSF"],
            ca_led=False,
            plastic_related=None,
            domain_tags=[],
        ),
        _grant(
            grant_key="0000000000000003",
            source="ca_sea_grant",
            source_award_id="SYN-3",
            org="Synthetic CSU Campus",
            org_state="CA",
            start=date(2025, 7, 1),
            amount=None,
            currency=None,
            funder="California Ocean Protection Council (OPC); NOAA",
            program="Healthy Coastal Ecosystems",
            funder_chain=["California Ocean Protection Council", "California Sea Grant"],
            plastic_related=False,
            domain_tags=["air", "wastewater_and_treatment"],
        ),
        _grant(
            grant_key="0000000000000004",
            source="opc_council",
            source_award_id="SYN-4",
            org=None,
            org_state=None,
            start=None,
            end=None,
            amount=250000.0,
            funder="California Ocean Protection Council",
            program="Council approval",
            funder_chain=["California Ocean Protection Council"],
            ca_led=None,
        ),
        _grant(
            grant_key="0000000000000005",
            source="usaspending",
            source_award_id="SYN-5",
            org="Synthetic Company",
            org_state=None,
            start=date(2024, 1, 15),
            amount=7000.0,
            funder="Environmental Protection Agency",
            program="EPA",
            funder_chain=["Environmental Protection Agency", "EPA Office"],
            pi_names=[],
            ca_led=None,
        ),
        _grant(
            grant_key="0000000000000006",
            source="zz_unknown_feed",
            source_award_id="SYN-6",
            org="Synthetic University",
            start=date(2023, 6, 1),
            amount=10.0,
            funder="Mystery Fund",
            funder_chain=["Mystery Fund"],
        ),
    ]


INSTITUTIONS = [
    {"display_name": "Synthetic University", "ror_id": "https://ror.org/0abc", "atlas_type": "UC"},
    {"display_name": "Other Institute", "ror_id": None, "atlas_type": "nonprofit/NGO"},
    {"display_name": "Synthetic CSU Campus", "ror_id": None, "atlas_type": "CSU"},
    {"display_name": "Synthetic Company", "ror_id": None, "atlas_type": "company"},
    {"display_name": "Ambiguous Lab", "ror_id": None, "atlas_type": "company"},
    {"display_name": "Ambiguous Lab", "ror_id": None, "atlas_type": "private"},
]


def _payload(rows: list[dict] | None = None) -> dict:
    return ge.build_payload(
        _synthetic_rows() if rows is None else rows,
        INSTITUTIONS,
        generated_at=GENERATED,
    )


def _write_merged(path: Path, rows: list[dict]) -> Path:
    table = pa.Table.from_pylist(rows, schema=GRANT_SCHEMA)
    pq.write_table(table, path)
    return path


def test_funder_type_by_source() -> None:
    assert ge.funder_type("nih_reporter") == "federal"
    assert ge.funder_type("nsf_awards") == "federal"
    assert ge.funder_type("usaspending") == "federal"
    assert ge.funder_type("ca_sea_grant") == "state"
    assert ge.funder_type("opc_council") == "state"
    assert ge.funder_type("scc_board") == "state"
    assert ge.funder_type("zz_unknown_feed") == "other"


def test_fiscal_year_conventions() -> None:
    # Federal fiscal year runs October to September and takes the ending year.
    assert ge.fiscal_year(date(2024, 10, 1), "nih_reporter") == 2025
    assert ge.fiscal_year(date(2024, 9, 30), "nih_reporter") == 2024
    # State fiscal year runs July to June.
    assert ge.fiscal_year(date(2024, 7, 1), "opc_council") == 2025
    assert ge.fiscal_year(date(2024, 6, 30), "opc_council") == 2024
    # Other sources use the calendar year.
    assert ge.fiscal_year(date(2024, 3, 1), "zz_unknown_feed") == 2024
    assert ge.fiscal_year(None, "nih_reporter") is None


def test_amount_basis_per_source_and_default() -> None:
    assert "fiscal-year total cost" in ge.amount_basis("nih_reporter")
    assert "estimatedTotalAmt" in ge.amount_basis("nsf_awards")
    assert "obligated" in ge.amount_basis("usaspending")
    assert "as announced" in ge.amount_basis("ca_sea_grant")
    assert ge.amount_basis("zz_unknown_feed") == ge.DEFAULT_AMOUNT_BASIS


def test_row_mapping_fields_and_pi_limit() -> None:
    payload = _payload()
    rows = {row["grant_key"]: row for row in payload["rows"]}
    nih = rows["0000000000000001"]
    assert set(nih) == set(ge.ROW_KEYS)
    assert nih["pi_names"] == ["Ada Lovelace", "Grace Hopper", "Alan Turing"]
    assert nih["amount"] == 100000.46
    assert nih["start"] == "2024-10-01"
    assert nih["fiscal_year"] == 2025
    assert nih["funder_type"] == "federal"
    assert nih["funder_chain"] == ["NIH", "NIEHS"]
    assert nih["institution_type"] == "UC"  # joined on exact normalized name
    assert nih["plastic_related"] is True
    assert nih["ca_led"] is True

    sea = rows["0000000000000003"]
    assert sea["amount"] is None and sea["currency"] is None
    assert sea["funder_type"] == "state"
    assert sea["plastic_related"] is False
    assert sea["institution_type"] == "CSU"

    nsf = rows["0000000000000002"]
    assert nsf["plastic_related"] is None  # unknown stays null, never false
    assert nsf["ca_led"] is False
    assert nsf["domain_tags"] == []


def test_institution_type_join_and_unknown_fallbacks() -> None:
    rows = {row["grant_key"]: row for row in _payload()["rows"]}
    assert rows["0000000000000005"]["institution_type"] == "company"
    # Conflicting institution types for one name never guess.
    _, by_name = ge.build_institution_index(INSTITUTIONS)
    assert by_name["ambiguous lab"] == "unknown"
    assert ge.institution_type("Ambiguous Lab", None, {}, by_name) == "unknown"
    assert rows["0000000000000004"]["institution_type"] == "unknown"  # no org
    assert rows["0000000000000006"]["institution_type"] == "UC"


def test_ror_join_preferred_when_present() -> None:
    by_ror, by_name = ge.build_institution_index(INSTITUTIONS)
    assert by_ror == {"0abc": "UC"}
    assert ge.institution_type("Unrelated Name", "https://ror.org/0abc", by_ror, by_name) == "UC"
    assert ge.institution_type("Ambiguous Lab", None, by_ror, by_name) == "unknown"


def test_no_abstract_or_contact_fields_leak() -> None:
    payload = _payload()
    text = json.dumps(payload)
    assert SECRET not in text
    assert "abstract" not in text
    assert "email" not in text.lower()
    for row in payload["rows"]:
        assert set(row) == set(ge.ROW_KEYS)


def test_sources_and_counts() -> None:
    payload = _payload()
    assert payload["counts"] == {"input_rows": 6, "exported_rows": 6, "undated_rows": 1}
    assert payload["sources"]["nih_reporter"]["rows"] == 1
    assert payload["sources"]["ca_sea_grant"]["amount_rows"] == 0
    assert payload["sources"]["zz_unknown_feed"]["funder_type"] == "other"
    assert payload["caveat"] == ge.CAVEAT


def test_aggregates_match_row_totals() -> None:
    payload = _payload()
    rows = [row for row in payload["rows"] if row["fiscal_year"] is not None]
    by_year = payload["aggregates"]["by_year_funder_type"]
    assert sum(item["count"] for item in by_year) == len(rows)
    for item in by_year:
        members = [
            row
            for row in rows
            if row["fiscal_year"] == item["fiscal_year"]
            and row["funder_type"] == item["funder_type"]
        ]
        assert item["count"] == len(members)
        assert item["amount_sum"] == round(sum(r["amount"] or 0 for r in members), 2)
        assert item["amount_count"] == sum(r["amount"] is not None for r in members)

    by_type = payload["aggregates"]["by_institution_type"]
    assert sum(item["count"] for item in by_type) == len(payload["rows"])
    assert {item["institution_type"] for item in by_type} >= {"UC", "unknown"}


def test_output_is_deterministic_and_order_independent(tmp_path: Path) -> None:
    rows = _synthetic_rows()
    first = ge.serialize(_payload(rows))
    second = ge.serialize(_payload(list(reversed(rows))))
    assert first == second
    rows_out = json.loads(first)["rows"]
    order = [(row["start"] or "9999-12-31", row["grant_key"]) for row in rows_out]
    assert order == sorted(order)


def test_duplicate_grant_keys_are_rejected() -> None:
    rows = _synthetic_rows()
    rows[1]["grant_key"] = rows[0]["grant_key"]
    with pytest.raises(ValueError, match="unique"):
        _payload(rows)


def test_build_from_paths_writes_compact_file_with_small_gzip(tmp_path: Path) -> None:
    merged = _write_merged(tmp_path / "grants_merged.parquet", _synthetic_rows())
    institutions = tmp_path / "institutions.parquet"
    pq.write_table(
        pa.Table.from_pylist(
            [
                {
                    "display_name": row["display_name"],
                    "ror_id": row["ror_id"],
                    "atlas_type": row["atlas_type"],
                }
                for row in INSTITUTIONS
            ]
        ),
        institutions,
    )
    output = tmp_path / "out" / "grants.json"
    summary = ge.build_from_paths(
        merged=merged,
        institutions=institutions,
        dedupe_map=None,
        output=output,
        generated_at=GENERATED,
    )
    assert summary["exported_rows"] == 6
    assert summary["gzip_bytes"] < 1_000_000
    data = output.read_bytes()
    assert data == ge.serialize(json.loads(data))
    again = tmp_path / "again.json"
    ge.build_from_paths(
        merged=merged,
        institutions=institutions,
        dedupe_map=None,
        output=again,
        generated_at=GENERATED,
    )
    assert again.read_bytes() == data


def test_national_payload_privacy_geography_contract_and_size(tmp_path: Path) -> None:
    national_rows = [
        _grant(
            grant_key="1000000000000001",
            source="usaspending",
            source_award_id="US-1",
            org_state="VA",
            start=date(2024, 10, 1),
            title="DoD microplastic research",
            url="http://example.test/unsafe",
        ),
        _grant(
            grant_key="1000000000000002",
            source="nsf_awards",
            source_award_id="NSF-2",
            org_state=None,
            title="Unknown plastic research",
        ),
        _grant(
            grant_key="1000000000000003",
            source="nih_reporter",
            source_award_id="NIH-3",
            title="US performance nanoplastic research",
        ),
    ]
    payload = ge.build_national_payload(
        {
            "usaspending": [national_rows[0]],
            "nsf_awards": [national_rows[1]],
            "nih_reporter": [national_rows[2]],
        },
        generated_at=GENERATED,
        state_metadata={
            "usaspending": {
                "provenance": {"1000000000000001": ["2025:us_contracts", "2025:us_recipient"]}
            }
        },
    )
    rows = {row["id"]: row for row in payload["rows"]}
    assert payload["schema_version"] == "funding-awards-v1"
    assert rows["1000000000000001"]["record_type"] == "contract"
    assert rows["1000000000000001"]["scope_basis"] == "united-states:recipient"
    assert rows["1000000000000001"]["geography_basis"] == "recipient"
    assert rows["1000000000000001"]["url"] is None
    assert rows["1000000000000002"]["scope_basis"] == "unassigned"
    assert "pi_names" not in rows["1000000000000001"]
    assert "abstract" not in rows["1000000000000001"]
    assert payload["privacy"] == {"public_only": True, "contains_personal_data": False}
    assert ge.write_national_payload(payload, tmp_path / "national.json")["raw_bytes"] < 2_000_000
    rows["1000000000000002"]["title"] = "Contact person@private.example"
    with pytest.raises(ValueError, match="email-like"):
        ge.write_national_payload(payload, tmp_path / "bad.json")


def test_national_row_joins_institution_type_by_name_and_adds_sector() -> None:
    row = _grant(
        grant_key="1000000000000006",
        source_award_id="NAME-JOIN",
        org="Synthetic University",
        org_ror=None,
    )
    payload = ge.build_national_payload(
        {"nih_reporter": [row]},
        generated_at=GENERATED,
        institutions=[{"display_name": "Synthetic University", "ror_id": None, "atlas_type": "UC"}],
    )
    exported = payload["rows"][0]
    assert exported["institution_type"] == "UC"
    assert exported["sector"] == "academia"
    assert exported["sector_detail"] == "university"
    assert payload["sector_labels"]["academia"] == "Academia"


def test_national_payload_carries_only_eligible_older_rows() -> None:
    previous_rows = []
    for key, year in (
        ("4000000000000001", 2020),
        ("4000000000000002", 2026),
        ("4000000000000003", 2022),
        ("4000000000000004", 2023),
    ):
        prior = ge.build_national_payload(
            {
                "nih_reporter": [
                    _grant(
                        grant_key=key,
                        source_award_id=key,
                        start=date(year - 1, 10, 1),
                    )
                ]
            },
            generated_at=GENERATED,
        )
        previous_rows.extend(prior["rows"])

    current = _grant(
        grant_key="4000000000000005",
        source_award_id="CURRENT",
        start=date(2025, 10, 1),
    )
    payload = ge.build_national_payload(
        {"nih_reporter": [current]},
        generated_at=GENERATED,
        previous_rows=previous_rows,
        window_start_fy=2026,
        pending_review={"4000000000000003"},
        relevance={"4000000000000004": False},
        owner_reviewed={"4000000000000004"},
    )

    ids = {row["id"] for row in payload["rows"]}
    assert ids == {"4000000000000001", "4000000000000005"}
    assert payload["counts"]["carried_forward_rows"] == 1
    carried = next(row for row in payload["rows"] if row["id"] == "4000000000000001")
    assert {key: value for key, value in carried.items() if key != "institution_type"} == {
        key: value for key, value in previous_rows[0].items() if key != "institution_type"
    }
    assert carried["institution_type"] == "unknown"
    assert carried["sector"] == "academia"
    assert carried["sector_detail"] == "university"


def test_national_carry_forward_is_idempotent() -> None:
    current_rows = [
        _grant(grant_key="4100000000000001", source_award_id="CURRENT", start=date(2025, 10, 1))
    ]
    older_payload = ge.build_national_payload(
        {
            "nih_reporter": [
                _grant(
                    grant_key="4100000000000002",
                    source_award_id="OLD",
                    start=date(2020, 10, 1),
                )
            ]
        },
        generated_at=GENERATED,
    )
    first = ge.build_national_payload(
        {"nih_reporter": current_rows},
        generated_at=GENERATED,
        previous_rows=older_payload["rows"],
        window_start_fy=2026,
    )
    second = ge.build_national_payload(
        {"nih_reporter": current_rows},
        generated_at=GENERATED,
        previous_rows=first["rows"],
        window_start_fy=2026,
    )
    assert ge.serialize(first) == ge.serialize(second)


def test_national_export_cli_rejects_schema_mismatch_and_defaults_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import scripts.build_grants_export as cli

    invalid = tmp_path / "other-schema.json"
    invalid.write_text(json.dumps({"schema_version": "other"}), encoding="utf-8")
    assert (
        cli.main(
            [
                "--scope",
                "national",
                "--carry-forward",
                str(invalid),
                "--output",
                str(tmp_path / "out.json"),
                "--national-dir",
                str(tmp_path / "empty"),
            ]
        )
        == 1
    )

    old_payload = ge.build_national_payload(
        {
            "nih_reporter": [
                _grant(
                    grant_key="4200000000000001",
                    source_award_id="OLD",
                    start=date(2020, 10, 1),
                )
            ]
        },
        generated_at=GENERATED,
    )
    valid = tmp_path / "valid.json"
    valid.write_bytes(ge.serialize(old_payload))
    observed: dict[str, int | None] = {}
    original = cli.build_national_payload

    def capture_window(*args: object, **kwargs: object) -> dict:
        observed["window_start_fy"] = kwargs.get("window_start_fy")
        return original(*args, **kwargs)

    monkeypatch.setattr(cli, "build_national_payload", capture_window)
    result = tmp_path / "default-window.json"
    assert (
        cli.main(
            [
                "--scope",
                "national",
                "--carry-forward",
                str(valid),
                "--output",
                str(result),
                "--national-dir",
                str(tmp_path / "empty"),
            ]
        )
        == 0
    )
    assert observed["window_start_fy"] == 2026


def test_national_abstract_strong_term_is_held_until_owner_approves() -> None:
    rows = [
        _grant(
            grant_key="3000000000000001",
            source_award_id="TITLE",
            title="Microplastic monitoring project",
            abstract="A brief program description.",
        ),
        _grant(
            grant_key="3000000000000002",
            source_award_id="PENDING",
            title="Pending water monitoring project",
            abstract="Microplastics are measured in the watershed.",
            org="Pending Research Institute",
            amount=200000.0,
        ),
        _grant(
            grant_key="3000000000000003",
            source_award_id="APPROVED",
            title="Approved water monitoring project",
            abstract="Microplastics are measured in the watershed.",
            org="Approved Research Institute",
            amount=300000.0,
        ),
        _grant(
            grant_key="3000000000000004",
            source_award_id="DECLINED",
            title="Declined water monitoring project",
            abstract="Microplastics are measured in the watershed.",
            org="Declined Research Institute",
            amount=400000.0,
        ),
    ]
    payload = ge.build_national_payload(
        {"nih_reporter": rows},
        generated_at=GENERATED,
        query_config=load_query_config(Path("config/queries.yml")),
        relevance={
            "3000000000000003": True,
            "3000000000000004": False,
        },
        owner_reviewed={"3000000000000003", "3000000000000004"},
    )

    assert {row["id"] for row in payload["rows"]} == {
        "3000000000000001",
        "3000000000000003",
    }
    assert payload["counts"]["held_for_review"] == 1


def test_pending_queue_override_is_held_even_without_a_strong_term() -> None:
    rows = [
        _grant(
            grant_key="3000000000000005",
            source_award_id="QUEUED",
            title="Queued water monitoring project",
            abstract="A brief program description.",
            org="Queued Research Institute",
        )
    ]
    common = {
        "generated_at": GENERATED,
        "query_config": load_query_config(Path("config/queries.yml")),
        "relevance": {"3000000000000005": True},
        "owner_reviewed": set(),
    }
    published = ge.build_national_payload({"nih_reporter": rows}, **common)
    held = ge.build_national_payload(
        {"nih_reporter": rows}, pending_review={"3000000000000005"}, **common
    )

    assert [row["id"] for row in published["rows"]] == ["3000000000000005"]
    assert held["rows"] == []
    assert held["counts"]["held_for_review"] == 1


def test_pending_review_loader_reads_only_undecided_national_rows(tmp_path: Path) -> None:
    from atlas.build.curation import GRANT_RELEVANCE_HEADER, load_grant_pending_review

    rows = {
        "a": ("national: strong term in description only", "pending"),
        "b": ("national: strong term in description only", "confirmed"),
        "c": ("assisted call", ""),
        "d": ("national: strong term in description only", ""),
    }
    lines = [",".join(GRANT_RELEVANCE_HEADER)]
    for key, (reason, review) in rows.items():
        values = {"grant_key": key, "plastic_related": "true", "reason": reason}
        values["owner_review"] = review
        lines.append(",".join(values.get(column, "") for column in GRANT_RELEVANCE_HEADER))
    path = tmp_path / "grant_relevance.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    assert load_grant_pending_review(path) == {"a", "d"}


def test_missing_national_source_is_reported_without_blocking_others() -> None:
    payload = ge.build_national_payload(
        {"nsf_awards": [_grant(grant_key="1000000000000004", source="nsf_awards")]},
        generated_at=GENERATED,
    )
    assert payload["sources"]["usaspending"]["available"] is False
    assert payload["sources"]["nih_reporter"]["available"] is False
    assert payload["sources"]["nsf_awards"]["exported_rows"] == 1


def test_california_payload_bytes_ignore_national_only_rows() -> None:
    california_rows = _synthetic_rows()
    before = ge.serialize(ge.build_payload(california_rows, INSTITUTIONS, generated_at=GENERATED))
    national_only_rows = [_grant(grant_key="2000000000000001", org_state="NY")]
    national_payload = ge.build_national_payload(
        {"nih_reporter": national_only_rows}, generated_at=GENERATED
    )
    assert national_payload["counts"]["input_rows"] == 1
    after = ge.serialize(ge.build_payload(california_rows, INSTITUTIONS, generated_at=GENERATED))
    assert before == after
