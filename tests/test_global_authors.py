from __future__ import annotations

import gzip
import json
from hashlib import sha256

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.build.global_authors import (
    _assert_no_email,
    author_shard_key,
    build_author_shards,
    search_prefixes,
)
from atlas.build.region_export import AUTHOR_FILE_KEYS, AUTHOR_FILE_TOP_KEYS, AUTHOR_FILE_WORK_KEYS
from atlas.ingest.global_partition import (
    AUTHORSHIPS_SCHEMA,
    INSTITUTIONS_SCHEMA,
    WORK_REGIONS_SCHEMA,
    WORKS_SCHEMA,
)
from scripts import build_global_author_shards
from scripts.build_global_author_records import SCHEMA as RECORDS_SCHEMA


def _partition(path, *, reverse=False):
    path.mkdir()
    works = [
        {
            "work_id": f"W{i}",
            "title": f"Microplastic work {i}",
            "publication_year": year,
            "cited_by_count": i,
            "primary_topic_name": "Microplastics",
        }
        for i, year in enumerate((2020, None, 2024), start=1)
    ]
    authorships = [
        {
            "work_id": work["work_id"],
            "author_id": aid,
            "author_name": name,
            "author_position": position,
            "institution_id": institution,
            "author_orcid": "https://orcid.org/0000-0000-0000-0001" if aid == "A1" else None,
        }
        for work in works
        for aid, name, position, institution in (
            ("A1", "Émile Ångström", 0, "I1"),
            ("A1", "Émile Ångström", 0, "I2"),
            ("A2", "李小龍", 1, "I3"),
        )
    ]
    authorships.append(
        {"work_id": "W1", "author_id": "A3", "author_name": "Solo", "author_position": 2}
    )
    records = [
        {
            "author_id": aid,
            "name": name,
            "works_count": count,
            "first_year": 2020,
            "last_year": 2024,
            "citations_sum": 6,
            "countries": ["GB", "SE"] if aid == "A1" else [],
            "top_topics": ["Microplastics", "Marine science"],
            "last_institution_ids": ["I1", "I2"] if aid == "A1" else [],
            "h_index": 11 if aid == "A1" else None,
            "counts_by_year": (
                [{"year": 2024, "cited_by_count": 17}, {"year": 2021, "cited_by_count": 5}]
                if aid == "A1"
                else []
            ),
        }
        for aid, name, count in (
            ("A1", "Émile Ångström", 3),
            ("A2", "李小龍", 3),
            ("A3", "Solo", 1),
        )
    ]
    regions = [
        {"work_id": f"W{i}", "region_kind": "country", "region_code": code}
        for i, code in ((1, "GB"), (2, "SE"), (3, "SE"), (3, "SE"))
    ]
    institutions = [
        {"institution_id": "I1", "display_name": "Institute one"},
        {"institution_id": "I2", "display_name": "Institute two"},
        {"institution_id": "I3", "display_name": "Coauthor institution"},
    ]
    for filename, rows, schema in (
        ("works", works, WORKS_SCHEMA),
        ("authorships", authorships, AUTHORSHIPS_SCHEMA),
        ("institutions", institutions, INSTITUTIONS_SCHEMA),
        ("work_regions", regions, WORK_REGIONS_SCHEMA),
        ("author_records", records, RECORDS_SCHEMA),
    ):
        pq.write_table(
            pa.Table.from_pylist(rows[::-1] if reverse else rows, schema=schema),
            path / f"{filename}.parquet",
        )
    return path


def _raw_cache(path):
    pages = path / "pages"
    pages.mkdir(parents=True)
    header = {"record_type": "page_header", "query_version": "fixture", "query_hash": "fixture"}
    work = {
        "id": "https://openalex.org/W3",
        "primary_location": {"source": {"display_name": "Journal"}},
        "open_access": {"oa_url": "https://example.org/work"},
        "abstract_inverted_index": {"ABSTRACT_SENTINEL": [0]},
    }
    with gzip.open(pages / "fixture.jsonl.gz", "wt", encoding="utf-8") as stream:
        stream.write(json.dumps(header) + "\n" + json.dumps(work) + "\n")
    return path


def _json(path):
    return json.loads(path.read_bytes())


def test_profiles_and_search_are_deterministic(tmp_path):
    raw = _raw_cache(tmp_path / "raw")
    outputs = []
    for name, reverse in (("one", False), ("two", True)):
        partition = _partition(tmp_path / name, reverse=reverse)
        output = partition / "author_shards"
        manifest = build_author_shards(
            partition,
            partition / "author_records.parquet",
            output,
            raw_dir=raw,
            shard_count=8,
            generated_at="2026-11-28T12:00:00Z",
        )
        assert manifest == _json(output / "manifest.json")
        assert manifest["shard_count"] == 8 and manifest["author_count"] == 2
        snapshot = {}
        for key, info in manifest["objects"].items():
            data = (output / key).read_bytes()
            assert info == {"sha256": sha256(data).hexdigest(), "bytes": len(data)}
            assert b"ABSTRACT_SENTINEL" not in data
            snapshot[key] = data
        outputs.append({**snapshot, "manifest.json": (output / "manifest.json").read_bytes()})
    assert outputs[0] == outputs[1]

    first = tmp_path / "one" / "author_shards"
    profile = _json(first / author_shard_key("A1", 8))["authors"]["A1"]
    assert profile.keys() == AUTHOR_FILE_TOP_KEYS
    author = profile["author"]
    assert author.keys() <= AUTHOR_FILE_KEYS | {"countries", "top_topics"}
    assert author["countries"] == ["GB", "SE"] and author["h_index"] == 11
    assert author["top_topics"] == ["Microplastics", "Marine science"]
    assert author["affiliation_history"][1]["years"] == [2020, 2024]
    assert author["citations_by_year"][-1] == {"year": 2026, "all": 0, "plastic": None}
    assert {row["year"]: row["all"] for row in author["citations_by_year"]}[2024] == 17
    assert {row["year"]: row["all"] for row in author["citations_by_year"]}[2021] == 5
    assert all(item["id"] != "I3" for item in author["affiliation_history"])
    a2 = _json(first / author_shard_key("A2", 8))["authors"]["A2"]["author"]
    assert a2["affiliation_history"] == [
        {"id": "I3", "name": "Coauthor institution", "years": [2020, 2024]}
    ]
    assert author["primary_affiliations"][0]["name"] == "Institute one"
    assert "ca_works_count" not in author
    assert [work["work_id"] for work in profile["works"]] == ["W3", "W1", "W2"]
    assert profile["works"][0]["journal"] == "Journal"
    assert profile["works"][0]["oa_url"] == "https://example.org/work"
    assert profile["works"][0]["author_institution_ids"] == ["I1", "I2"]
    assert profile["works"][0]["author_ids"] == ["A1", "A2"]
    assert profile["works"][1]["author_count"] == 3
    assert "year" not in profile["works"][2]
    for work in profile["works"]:
        assert work.keys() <= AUTHOR_FILE_WORK_KEYS - {"abstract"}
        assert all(value is not None for value in work.values())
    expected = {"entries": [["A1", "Émile Ångström", 3, "SE"]]}
    assert _json(first / "search/an.json") == _json(first / "search/em.json") == expected
    assert _json(first / "search/李小.json")["entries"] == [["A2", "李小龍", 3, None]]
    assert not (first / "search/so.json").exists()


def test_default_hash_prefix_and_name_folding():
    prefix = sha256(b"A123").hexdigest()[:3]
    assert author_shard_key("A123") == f"authors/{prefix[:2]}/{prefix}.json"
    assert search_prefixes("Ångström, Émile") == {"an"}
    assert search_prefixes("Émile Ångström") == {"em", "an"}
    assert search_prefixes("") == {"_"}


def test_build_cli_reports_sizes_and_keeps_manifest_on_identical_rebuild(tmp_path, capsys):
    partition = _partition(tmp_path / "fixture")
    args = ["--partition", str(partition), "--shard-count", "2"]
    assert build_global_author_shards.main([*args, "--generated-at", "2026-11-28T12:00:00Z"]) == 0
    output = partition / "author_shards"
    manifest = (output / "manifest.json").read_bytes()
    assert build_global_author_shards.main(args) == 0
    assert (output / "manifest.json").read_bytes() == manifest
    out = capsys.readouterr().out
    assert "2 authors, 2 profile shards" in out
    assert "total" in out and "max profile shard" in out and "p50" in out


def test_build_rejects_records_from_a_different_partition(tmp_path):
    partition = _partition(tmp_path / "fixture")
    records_path = partition / "author_records.parquet"
    rows = pq.read_table(records_path).to_pylist()
    rows[0]["works_count"] += 1
    pq.write_table(pa.Table.from_pylist(rows, schema=RECORDS_SCHEMA), records_path)
    with pytest.raises(ValueError, match="disagree on work counts"):
        build_author_shards(partition, records_path, partition / "author_shards")


def test_enrichment_sidecar_merges_optional_fields_and_omits_missing_sources(tmp_path):
    partition = _partition(tmp_path / "fixture")
    enrichment = tmp_path / "enrichment.json"
    enrichment.write_text(
        json.dumps(
            {
                "authors": {
                    "A1": {
                        "profile": {
                            "biography": "A bio jane@example.org",
                            "links": [
                                {"label": "Old", "url": "http://example.org"},
                                {"label": "Lab jane@example.org", "url": "https://example.org"},
                            ],
                            "keywords": ["plastics"],
                        },
                        "photo": {
                            "url": "https://upload.wikimedia.org/photo.jpg",
                            "licence": "CC BY 4.0",
                            "credit": "Jane Doe",
                            "source": "https://commons.wikimedia.org/wiki/File:photo.jpg",
                        },
                        "datasets": [{"doi": "10.1234/data", "title": "Dataset"}],
                        "funders": ["Funder jane@example.org"],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    output = partition / "author_shards"
    build_author_shards(
        partition,
        partition / "author_records.parquet",
        output,
        enrichment_path=enrichment,
        shard_count=8,
        generated_at="fixed",
    )
    payload = _json(output / author_shard_key("A1", 8))["authors"]["A1"]
    author = payload["author"]
    assert author["profile"]["biography"] == "A bio [email removed]"
    assert author["profile"]["links"] == [
        {"label": "Lab [email removed]", "url": "https://example.org"}
    ]
    assert author["photo"]["licence"] == "CC BY 4.0"
    assert author["datasets"][0]["doi"] == "10.1234/data"
    assert author["funders"] == ["Funder [email removed]"]
    assert "profile" not in _json(output / author_shard_key("A2", 8))["authors"]["A2"]["author"]


def test_shard_email_guard_reports_id_and_path_without_value():
    with pytest.raises(ValueError) as error:
        _assert_no_email({"author": {"profile": {"keywords": ["jane@example.org"]}}}, "A1")
    assert "A1 author.profile.keywords[0]" in str(error.value)
    assert "jane@example.org" not in str(error.value)
