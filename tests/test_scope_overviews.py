from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from atlas.build.region_pages import validate_payload
from atlas.build.scope_overviews import build_scope_payloads, write_scope_payloads


def _fixture(root: Path) -> tuple[Path, Path, Path]:
    partition = root / "partition"
    partition.mkdir()
    works = [
        {
            "work_id": "W1",
            "publication_year": 2020,
            "pmid": "1",
            "primary_topic_id": "T1",
            "primary_topic_name": "Topic one",
        },
        {
            "work_id": "W2",
            "publication_year": 2022,
            "pmid": None,
            "primary_topic_id": "T2",
            "primary_topic_name": "Topic two",
        },
        {
            "work_id": "W3",
            "publication_year": 2024,
            "pmid": "3",
            "primary_topic_id": "T1",
            "primary_topic_name": "Topic one",
        },
        {
            "work_id": "W4",
            "publication_year": None,
            "pmid": None,
            "primary_topic_id": None,
            "primary_topic_name": None,
        },
    ]
    regions = [
        {"work_id": "W1", "region_kind": "country", "region_code": "KE"},
        {"work_id": "W1", "region_kind": "country", "region_code": "NG"},
        {"work_id": "W1", "region_kind": "country", "region_code": "CA"},
        {"work_id": "W1", "region_kind": "registry_region", "region_code": "ignored"},
        {"work_id": "W2", "region_kind": "country", "region_code": "KE"},
        {"work_id": "W2", "region_kind": "country", "region_code": "FR"},
        {"work_id": "W4", "region_kind": "country", "region_code": "US"},
        {"work_id": "W4", "region_kind": "country", "region_code": "ZZ"},
    ]
    authorships = [
        {
            "work_id": "W1",
            "author_id": "A1",
            "author_name": "Alice",
            "institution_id": "I1",
            "institution_name": "Kenya Institute",
            "institution_ror": "R1",
            "institution_country": "KE",
            "institution_type": "education",
        },
        {
            "work_id": "W1",
            "author_id": "A1",
            "author_name": "Alice",
            "institution_id": "I2",
            "institution_name": "Nigeria Institute",
            "institution_ror": "R2",
            "institution_country": "NG",
            "institution_type": "education",
        },
        {
            "work_id": "W1",
            "author_id": "A2",
            "author_name": "Bob",
            "institution_id": "I3",
            "institution_name": "Canada Institute",
            "institution_ror": "R3",
            "institution_country": "CA",
            "institution_type": "education",
        },
        {
            "work_id": "W2",
            "author_id": "A1",
            "author_name": "Alice",
            "institution_id": "I1",
            "institution_name": "Kenya Institute",
            "institution_ror": "R1",
            "institution_country": "KE",
            "institution_type": "education",
        },
        {
            "work_id": "W2",
            "author_id": "A3",
            "author_name": "Carol",
            "institution_id": "I4",
            "institution_name": "France Institute",
            "institution_ror": "R4",
            "institution_country": "FR",
            "institution_type": "education",
        },
        {
            "work_id": "W3",
            "author_id": "A4",
            "author_name": "Dana",
            "institution_id": "I5",
            "institution_name": "Asia Institute",
            "institution_ror": "R5",
            "institution_country": "JP",
            "institution_type": "education",
        },
        {
            "work_id": "W4",
            "author_id": "A5",
            "author_name": "Eve",
            "institution_id": "I6",
            "institution_name": "US Institute",
            "institution_ror": "R6",
            "institution_country": "US",
            "institution_type": "education",
        },
    ]
    pq.write_table(pa.Table.from_pylist(works), partition / "works.parquet")
    pq.write_table(pa.Table.from_pylist(regions), partition / "work_regions.parquet")
    pq.write_table(pa.Table.from_pylist(authorships), partition / "authorships.parquet")
    countries = root / "countries.json"
    countries.write_text(
        json.dumps(
            {
                "generated_at": "2026-12-01T00:00:00Z",
                "years": {"first": 1970, "last_complete": 2025, "partial": 2026},
            }
        ),
        encoding="utf-8",
    )
    names = root / "explore.json"
    names.write_text(
        json.dumps(
            {
                "countries": [
                    {"iso": code, "name": name}
                    for code, name in [
                        ("KE", "Kenya"),
                        ("NG", "Nigeria"),
                        ("CA", "Canada"),
                        ("FR", "France"),
                        ("US", "United States"),
                    ]
                ]
            }
        ),
        encoding="utf-8",
    )
    return partition, countries, names


def test_membership_deduplication_and_multi_continent_work(tmp_path: Path) -> None:
    partition, countries, names = _fixture(tmp_path)
    payloads = build_scope_payloads(partition, countries, names_path=names)
    africa = json.loads(payloads["africa"])
    north_america = json.loads(payloads["north-america"])
    world = json.loads(payloads["world"])

    assert africa["stats"]["works_total"] == 2  # W1's two African countries count once
    assert north_america["stats"]["works_total"] == 2  # W1 belongs to both continents; W4 is US
    assert world["stats"]["works_total"] == 4  # includes countryless W3? W3 has no country
    assert "ZZ" in world["countries"]  # unmapped codes remain visible in World coverage
    assert {row["id"] for row in world["top_researchers"]} >= {"A4", "A5"}
    assert africa["countries"] == ["KE", "NG"]
    assert "W" not in str(africa["countries"])
    assert world["kind"] == "world" and world["parent"] is None
    assert africa["kind"] == "continent" and africa["parent"] == "world"
    assert "partial" in africa["works_by_year"][-1]
    assert validate_payload(africa, aggregate=True) == []
    assert any("top-level keys differ" in issue for issue in validate_payload(africa))


def test_partner_country_exclusion_and_row_derived_rankings(tmp_path: Path) -> None:
    partition, countries, names = _fixture(tmp_path)
    africa = json.loads(build_scope_payloads(partition, countries, names_path=names)["africa"])

    assert africa["partner_countries"] == [
        {"iso": "CA", "name": "Canada", "works": 1},
        {"iso": "FR", "name": "France", "works": 1},
    ]
    assert africa["top_topics"][:2] == [
        {"id": "T1", "name": "Topic one", "count": 1},
        {"id": "T2", "name": "Topic two", "count": 1},
    ]
    assert [row["id"] for row in africa["top_institutions"]] == ["I1", "I2"]
    assert africa["top_researchers"][0] == {"id": "A1", "name": "Alice", "works": 2}
    assert all(set(row) == {"id", "name", "works"} for row in africa["top_researchers"])
    assert all(section["items"] == [] for section in africa["sections"])
    assert africa["added_by_day"] == {}


def test_repeat_build_is_byte_stable_and_check_mode(tmp_path: Path) -> None:
    partition, countries, names = _fixture(tmp_path)
    first = build_scope_payloads(partition, countries, names_path=names)
    second = build_scope_payloads(partition, countries, names_path=names)
    assert first == second
    out = tmp_path / "out"
    assert write_scope_payloads(first, out) == 0
    assert write_scope_payloads(second, out, check=True) == 0
