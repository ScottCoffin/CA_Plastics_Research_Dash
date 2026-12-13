from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.build import region_export
from atlas.build import scope_aggregate_views as aggregate_views
from atlas.build.scope_aggregate_views import (
    SCOPES,
    _bounded_counts,
    _build_evidence,
    build_scope_views,
    merge_shared_details,
)
from atlas.ingest import global_partition
from scripts import build_scope_views as scope_builder
from scripts.build_scope_views import main


def test_heatmap_summary_matches_partitions_with_overlaps_and_unknowns() -> None:
    works = [
        {
            "work_id": "a",
            "title": "A",
            "publication_year": 2024,
            "domain_tags": ["ocean", "unexpected"],
        },
        {"work_id": "b", "title": "B", "publication_year": None, "domain_tags": ["ocean", "ocean"]},
        {"work_id": "c", "title": "C", "publication_year": 2020, "domain_tags": []},
    ]
    files, _ = _build_evidence(works, {}, 1)
    summary = json.loads(files[Path("evidence_heatmap.json")])
    manifest = json.loads(files[Path("evidence_manifest.json")])
    core = json.loads(files[Path("evidence_core.json")])
    tags = core["lists"]["tag"]
    actual_matrix = Counter()
    actual_year = Counter()
    for part in manifest["partitions"]:
        rows = json.loads(files[Path(part["file"])])
        for i, year in enumerate(rows["year"]):
            for tag_id in set(rows["domain_tags"][i]):
                topic = tags[tag_id]
                actual_matrix[(topic, "__no_matrix__")] += 1
                if year is not None:
                    actual_year[(topic, str(year // 5 * 5))] += 1
    assert {(row, col): n for row, col, n in summary["matrix"]} == actual_matrix
    assert {(row, col): n for row, col, n in summary["year"]} == actual_year
    assert actual_matrix[("ocean", "__no_matrix__")] == 2
    assert actual_matrix[("unexpected", "__no_matrix__")] == 1
    assert actual_year[("ocean", "2020")] == 1


def test_heatmap_builder_rejects_count_disagreement(monkeypatch: pytest.MonkeyPatch) -> None:
    original = aggregate_views._heatmap_summary
    calls = 0

    def disagree(rows: list[dict]) -> dict:
        nonlocal calls
        calls += 1
        result = original(rows)
        if calls == 2:
            result["count"] += 1
        return result

    monkeypatch.setattr(aggregate_views, "_heatmap_summary", disagree)
    with pytest.raises(ValueError, match="differ from partitions"):
        _build_evidence([{"work_id": "a", "title": "A", "domain_tags": ["ocean"]}], {}, 1)


def _parquet(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), path)


def _global_data(root: Path) -> Path:
    data = root / "global"
    works = [
        {
            "work_id": "W0",
            "title": "Alpha",
            "doi": "10/x0",
            "publication_year": 2024,
            "publication_date": "2024-01-01",
            "type": "article",
            "cited_by_count": 5,
            "primary_topic_name": "Ocean",
            "domain_tags": ["plastic_pollution", "microplastics"],
        },
        {
            "work_id": "W1",
            "title": "Beta",
            "doi": "10/x1",
            "publication_year": 2024,
            "publication_date": "2024-01-01",
            "type": "article",
            "cited_by_count": 3,
            "primary_topic_name": "Ocean",
            "domain_tags": ["microplastics"],
        },
        {
            "work_id": "W2",
            "title": "Gamma",
            "publication_year": 2020,
            "publication_date": "2020-02-01",
            "type": "review",
            "cited_by_count": 1,
            "primary_topic_name": "Policy",
            "domain_tags": ["policy"],
        },
        {
            "work_id": "W3",
            "title": "No country",
            "publication_year": 2019,
            "publication_date": None,
            "type": "article",
            "cited_by_count": 0,
            "domain_tags": [],
        },
        {
            "work_id": "W4",
            "title": "Unknown",
            "publication_year": 2021,
            "publication_date": "2021-01-01",
            "type": "article",
            "cited_by_count": 2,
            "domain_tags": ["plastic_pollution"],
        },
    ]
    regions = [
        {"work_id": "W0", "region_kind": "country", "region_code": "US-CA"},
        {"work_id": "W0", "region_kind": "country", "region_code": "EG"},
        {"work_id": "W0", "region_kind": "country", "region_code": "ZZ"},
        {"work_id": "W1", "region_kind": "country", "region_code": "US"},
        {"work_id": "W2", "region_kind": "country", "region_code": "CN"},
        {"work_id": "W4", "region_kind": "other", "region_code": "ZA"},
    ]
    authorships = []
    for index, work in enumerate(works):
        authorships.append(
            {
                "work_id": work["work_id"],
                "author_position": 0,
                "author_id": f"A{index}",
                "author_name": f"Author {index}",
                "author_orcid": None,
                "institution_id": f"I{index % 2}",
                "institution_name": f"Institution {index % 2}",
                "institution_ror": None,
                "institution_country": "US",
                "institution_type": "education",
            }
        )
    _parquet(data / "works.parquet", works)
    raw_fields = [
        {
            "work_id": work["work_id"],
            "abstract": None,
            "topic_names": [
                "wastewater" if work["work_id"] == "W2" else work.get("primary_topic_name") or ""
            ],
            "primary_topic_name": work.get("primary_topic_name") or "",
            "journal": f"Journal {work['work_id']}" if work["work_id"] in {"W0", "W2"} else None,
            "is_oa": None,
            "oa_url": None,
            "first_seen": "",
        }
        for work in works
    ]
    pq.write_table(
        pa.Table.from_pylist(raw_fields, schema=global_partition.WORK_RAW_FIELDS_SCHEMA),
        data / "work_raw_fields.parquet",
    )
    _parquet(data / "work_regions.parquet", regions)
    _parquet(data / "authorships.parquet", authorships)
    _parquet(
        data / "institutions.parquet",
        [
            {
                "institution_id": "I0",
                "display_name": "Institution 0",
                "ror": None,
                "country_code": "US",
                "type": "education",
                "works_n": 3,
                "authors_n": 3,
                "first_year": 2019,
                "last_year": 2024,
            },
            {
                "institution_id": "I1",
                "display_name": "Institution 1",
                "ror": None,
                "country_code": "US",
                "type": "company",
                "works_n": 2,
                "authors_n": 2,
                "first_year": 2020,
                "last_year": 2021,
            },
        ],
    )
    return data


def _json(files: dict[Path, bytes], name: str):
    return json.loads(files[Path(name)])


def test_scope_union_world_and_multinational_membership_determinism(tmp_path: Path) -> None:
    data = _global_data(tmp_path)
    world = build_scope_views(data, "world", partition_size=2)
    africa = build_scope_views(data, "africa", partition_size=2)
    north_america = build_scope_views(data, "north-america", partition_size=2)
    asia = build_scope_views(data, "asia", partition_size=2)
    assert _json(world, "membership.json")["workIds"] == ["W0", "W1", "W2", "W3", "W4"]
    assert _json(africa, "membership.json")["workIds"] == ["W0"]
    assert _json(north_america, "membership.json")["workIds"] == ["W0", "W1"]
    assert _json(asia, "membership.json")["workIds"] == ["W2"]
    assert _json(world, "membership.json")["authorBasis"] == "affiliation-rows"
    assert world == build_scope_views(data, "world", partition_size=2)
    for scope, payload in (
        ("world", world),
        ("africa", africa),
        ("asia", asia),
        ("north-america", north_america),
    ):
        for name in ("topics_timeseries.json", "topic_bursts.json"):
            topic = json.loads(payload[Path(name)])
            assert topic["schema"] == "bq4-v1"
            assert topic["scope"] == scope
        series = json.loads(payload[Path("topics_timeseries.json")])
        work_counts = {row["year"]: row["count"] for row in series["plastic_related_by_year"]}
        assert work_counts == (
            {2020: 1, 2024: 2, 2019: 1, 2021: 1}
            if scope == "world"
            else {
                "africa": {2024: 1},
                "asia": {2020: 1},
                "north-america": {2024: 2},
            }[scope]
        )
    assert (
        _json(world, "membership.json")["membershipVersion"]
        == _json(build_scope_views(data, "world", partition_size=2), "membership.json")[
            "membershipVersion"
        ]
    )


def test_every_aggregate_scope_has_topics_with_per_year_work_totals(tmp_path: Path) -> None:
    data = _global_data(tmp_path)
    works_by_id = {
        "W0": 2024,
        "W1": 2024,
        "W2": 2020,
        "W3": 2019,
        "W4": 2021,
    }
    for scope in SCOPES:
        files = build_scope_views(data, scope, partition_size=2)
        membership = json.loads(files[Path("membership.json")])
        expected = Counter(works_by_id[work_id] for work_id in membership["workIds"])
        series = json.loads(files[Path("topics_timeseries.json")])
        bursts = json.loads(files[Path("topic_bursts.json")])
        assert series["schema"] == bursts["schema"] == "bq4-v1"
        assert series["scope"] == bursts["scope"] == scope
        assert {row["year"]: row["count"] for row in series["plastic_related_by_year"]} == dict(
            expected
        )


def test_matrix_tags_reach_the_aggregate_core_and_the_heatmap() -> None:
    works = [
        {"work_id": "a", "title": "A", "domain_tags": ["air"], "facet_tags": ["matrix:marine"]},
        {"work_id": "b", "title": "B", "domain_tags": ["air"], "facet_tags": []},
    ]
    files, _ = _build_evidence(works, {}, 10)
    tags = json.loads(files[Path("evidence_core.json")])["lists"]["tag"]
    manifest = json.loads(files[Path("evidence_manifest.json")])
    core = json.loads(files[Path(manifest["partitions"][0]["file"])])
    assert [[tags[i] for i in row] for row in core["facet_tags"]] == [["matrix:marine"], []]
    summary = json.loads(files[Path("evidence_heatmap.json")])
    assert summary["matrix"] == [["air", "__no_matrix__", 1], ["air", "matrix:marine", 1]]


def test_aggregate_works_carry_the_labeller_facet_tags() -> None:
    key = ("W1", False)
    raw = region_export.RawWorkFields()
    config = Path(__file__).resolve().parents[1] / "config"
    title = "Microplastics in river water and freshwater lakes"
    domain, facet = aggregate_views._tag_works([(key, title, None, raw)], config)[key]
    assert "matrix:freshwater" in facet
    assert domain == sorted(domain)


def test_raw_journals_and_domain_tags_fill_evidence_and_topics(tmp_path: Path) -> None:
    data = _global_data(tmp_path)
    files = build_scope_views(data, "world", partition_size=8)
    core_meta = _json(files, "views/evidence_core.json")
    core_manifest = _json(files, "views/evidence_manifest.json")
    core = _json(files, "views/" + core_manifest["partitions"][0]["file"])
    journals = core_meta["lists"]["journal"]
    tag_names = core_meta["lists"]["tag"]
    index = {work_id: n for n, work_id in enumerate(core["work_id"])}
    assert journals == ["Journal W0", "Journal W2"]
    assert core["journal"][index["W0"]] == journals.index("Journal W0")
    assert core["journal"][index["W2"]] == journals.index("Journal W2")
    assert core["journal"][index["W1"]] == -1
    assert core["domain_tags"][index["W0"]]
    assert "primary_topic_name" not in core_meta["lists"]
    raw_row = next(
        row
        for row in pq.read_table(data / "work_raw_fields.parquet").to_pylist()
        if row["work_id"] == "W0"
    )
    raw_row["topic_names"] = tuple(raw_row["topic_names"])
    expected_tags, _ = region_export._work_tags(
        "Alpha",
        None,
        region_export.RawWorkFields(
            **{key: value for key, value in raw_row.items() if key != "work_id"}
        ),
        region_export._load_yaml(Path(__file__).resolve().parents[1] / "config/queries.yml"),
        region_export._load_yaml(Path(__file__).resolve().parents[1] / "config/taxonomy.yml"),
    )
    assert [tag_names[ordinal] for ordinal in core["domain_tags"][index["W0"]]] == expected_tags
    topic_series = _json(files, "topics_timeseries.json")
    observed = tag_names[core["domain_tags"][index["W0"]][0]]
    topic_entry = next(row for row in topic_series["tags"] if row["tag"] == observed)
    assert {row["year"]: row["count"] for row in topic_entry["by_year"]}[2024] == 2
    facets = _json(files, "views/evidence_bundle/" + core_meta["bundleVersion"] + "/facets.json")
    assert "journal" in facets["values"]
    assert "topic" in facets["values"]
    assert "Journal W0" in {row["label"] for row in facets["values"]["journal"]}


def test_countries_metadata_makes_topic_outputs_repeatable_and_marks_partial_year(
    tmp_path: Path,
) -> None:
    data = _global_data(tmp_path)
    countries_path = tmp_path / "countries.json"
    countries_path.write_text(
        json.dumps(
            {
                "generated_at": "2026-12-07T00:00:00+00:00",
                "years": {"first": 2020, "last_complete": 2023, "partial": 2024},
            }
        ),
        encoding="utf-8",
    )

    first = build_scope_views(data, "world", countries_path=countries_path)
    second = build_scope_views(data, "world", countries_path=countries_path)
    assert first[Path("topics_timeseries.json")] == second[Path("topics_timeseries.json")]
    assert first[Path("topic_bursts.json")] == second[Path("topic_bursts.json")]

    series = _json(first, "topics_timeseries.json")
    assert series["as_of"] == "2026-12-07T00:00:00+00:00"
    partial_rows = [row for row in series["plastic_related_by_year"] if row["partial"]]
    assert partial_rows == [{"year": 2024, "count": 2, "partial": True}]


def test_without_countries_metadata_uses_only_input_works(tmp_path: Path) -> None:
    data = _global_data(tmp_path)
    files = build_scope_views(data, "world")
    series = _json(files, "topics_timeseries.json")

    assert series["as_of"] is None
    assert {row["year"] for row in series["plastic_related_by_year"]} == {
        2019,
        2020,
        2021,
        2024,
    }
    assert not any(row["partial"] for row in series["plastic_related_by_year"])


def test_shared_details_by_stable_id_without_scope_work_export(tmp_path: Path) -> None:
    data = _global_data(tmp_path)
    africa = build_scope_views(data, "africa", partition_size=2)
    north_america = build_scope_views(data, "north-america", partition_size=2)
    detail = next(path for path in africa if path.as_posix().startswith("shared/works/"))
    shard = json.loads(africa[detail])
    assert shard["schema"] == "shared-work-details-v1"
    assert detail.name.startswith(hashlib.sha256(b"W0").hexdigest()[:2] + ".")
    assert detail.stem.split(".")[1] == hashlib.sha256(africa[detail]).hexdigest()[:16]
    assert list(shard["records"]) == ["W0"]
    page = _json(africa, "views/evidence_detail/1.json")
    assert page["rows"][0]["work_id"] == "W0"
    assert "works_detail.json" not in {path.name for path in africa}
    assert _json(north_america, "views/evidence_detail/1.json")["rows"][0]["work_id"] == "W0"


def test_shared_shard_content_address_changes_only_with_content() -> None:
    path = Path("shared/works/ab." + "0" * 16 + ".json")
    first = {path: b'{"records":{"W0":{"title":"First"}}}\n'}
    assert merge_shared_details([first]) == merge_shared_details([first])
    changed = {path: b'{"records":{"W0":{"title":"Changed"}}}\n'}
    first_shards = merge_shared_details([first])
    changed_shards = merge_shared_details([changed])
    first_name = next(iter(first_shards))
    changed_name = next(iter(changed_shards))
    assert first_name != changed_name
    assert first_name.name.startswith("ab.") and changed_name.name.startswith("ab.")
    assert (
        first_name.name.split(".")[1] == hashlib.sha256(first_shards[first_name]).hexdigest()[:16]
    )
    assert (
        changed_name.name.split(".")[1]
        == hashlib.sha256(changed_shards[changed_name]).hexdigest()[:16]
    )


def test_evidence_partition_completeness_ordering_paging_and_cross_shard_counts(
    tmp_path: Path,
) -> None:
    data = _global_data(tmp_path)
    files = build_scope_views(data, "world", partition_size=2)
    manifest = _json(files, "views/evidence_manifest.json")
    assert manifest["partitionSize"] == 2
    partitions = [json.loads(files[Path("views") / p["file"]]) for p in manifest["partitions"]]
    assert [(part["start"], part["end"]) for part in partitions] == [(0, 2), (2, 4), (4, 5)]
    ids = [wid for part in partitions for wid in part["work_id"]]
    assert ids == ["W0", "W1", "W2", "W3", "W4"]
    assert len(ids) == sum(part["end"] - part["start"] for part in partitions) == manifest["count"]
    facets = _json(files, "views/evidence_bundle/" + manifest["bundleVersion"] + "/facets.json")
    assert facets["encoding"] == "posting-leb128-v1"
    assert [(part["start"], part["end"]) for part in facets["partitions"]] == [
        (0, 2),
        (2, 4),
        (4, 5),
    ]
    value_ids = {
        facet: {row["label"]: row["id"] for row in values}
        for facet, values in facets["values"].items()
    }
    assert "plastic" not in facets["values"]
    assert "ca_led" not in facets["values"]
    assert "oa" not in facets["values"]
    assert not any(path.as_posix().endswith(".bin") for path in files)
    decoded_by_partition = []
    encoded_ids_by_partition = []
    for partition in facets["partitions"]:
        payload = _json(files, "views/" + partition["file"])
        assert payload["schema"] == "evidence-facet-postings-v1"
        encoded_ids_by_partition.append(payload["postings"])
        decoded_facets = {}
        for facet, postings in payload["postings"].items():
            assert set(map(int, postings)) <= {
                value_ids[facet][label] for label in value_ids[facet]
            }
            decoded_facets[facet] = {}
            labels_by_id = {value: label for label, value in value_ids[facet].items()}
            for value_id, encoded in postings.items():
                data = __import__("base64").b64decode(encoded)
                ordinals = []
                value = shift = last = 0
                for byte in data:
                    value |= (byte & 127) << shift
                    if byte & 128:
                        shift += 7
                    else:
                        last += value
                        ordinals.append(last)
                        value = shift = 0
                assert ordinals == sorted(set(ordinals))
                assert all(
                    0 <= ordinal < partition["end"] - partition["start"] for ordinal in ordinals
                )
                decoded_facets[facet][labels_by_id[int(value_id)]] = ordinals
        decoded_by_partition.append(decoded_facets)
    # Dense reference membership for the first partition's Ocean topic is works 0 and 1.
    core_meta = _json(files, "views/evidence_core.json")
    topic_ids = core_meta["lists"]["tag"]
    shared_topic = topic_ids[partitions[0]["domain_tags"][0][0]]
    assert decoded_by_partition[0]["topic"][shared_topic] == [0, 1]
    second_topic = topic_ids[partitions[1]["domain_tags"][0][0]]
    assert decoded_by_partition[1]["topic"][second_topic] == [0]
    institution_value_id = value_ids["institution"]["I0"]
    assert str(institution_value_id) in encoded_ids_by_partition[0]["institution"]
    assert str(institution_value_id) in encoded_ids_by_partition[2]["institution"]
    counts = _json(files, "views/evidence_facet_counts.json")
    assert counts["schema"] == "evidence-facet-counts-v1"
    assert "otherCount" in counts["facets"]["institution"]
    assert len(files[Path("views/evidence_facet_counts.json")]) <= 150_000
    core = _json(files, "views/evidence_core.json")
    assert core["schema"] == "evidence-core-v1" and core["count"] == len(ids)
    details = [
        json.loads(files[Path(f"views/evidence_detail/{n}.json")])
        for n in range(1, core["detailPages"] + 1)
    ]
    ranked = [row["work_id"] for page in details for row in page["rows"]]
    assert ranked == ["W0", "W1", "W4", "W2", "W3"]
    assert [len(page["rows"]) for page in details] == [5]
    assert sum(len(part["work_id"]) for part in partitions) == len(ranked) == 5


def test_author_and_institution_pages_filters_and_hash_partitions(tmp_path: Path) -> None:
    files = build_scope_views(_global_data(tmp_path), "world", partition_size=3)
    authors = _json(files, "views/authors_summary.json")
    assert (authors["schema"], authors["count"], authors["pageSize"]) == (1, 5, 36)
    assert len(files[Path("views/authors_summary.json")]) <= 150_000
    assert all(len(facet["values"]) <= 100 for facet in authors["facetCounts"].values())
    first = _json(files, "views/authors_pages/1.json")
    assert [row["author_id"] for row in first] == ["A0", "A1", "A2", "A3", "A4"]
    assert first[0]["work_count"] == 1
    author_index = _json(files, "views/authors_index.json")
    author_parts = [
        json.loads(files[Path("views") / part["file"]]) for part in author_index["partitions"]
    ]
    assert [part["end"] - part["start"] for part in author_parts] == [3, 2]
    assert author_parts[0]["postings"]["institution"]["I0"] == [0, 2]
    assert author_parts[0]["facetCounts"]["institution"]["I0"] == 2
    search = _json(files, "views/authors_search.json")
    assert len(search["partitions"]) == 2
    institution_summary = _json(files, "views/institutions_summary.json")
    assert institution_summary["count"] == 2
    assert len(files[Path("views/institutions_summary.json")]) <= 150_000
    assert all(
        len(value["values"]) <= 100
        for value in institution_summary["facetCounts"].values()
        if isinstance(value, dict)
    )
    assert institution_summary["partitions"] == sorted(institution_summary["partitions"])
    indexed = [
        json.loads(files[path])
        for path in files
        if path.as_posix().startswith("views/institutions_index/")
    ]
    assert sum(len(part["rows"]) for part in indexed) == 2
    assert sum(sum(part["facetCounts"]["type"].values()) for part in indexed) == 2
    institutions = _json(files, "views/institutions_pages/1.json")
    assert [row["institution"]["inst_id"] for row in institutions] == ["I0", "I1"]
    assert len(files[Path("views/authors_index.json")]) <= 100_000


def test_summary_facet_counts_keep_top_hundred_and_other_count() -> None:
    bounded = _bounded_counts({f"v{i:03}": 101 - i for i in range(101)})
    assert len(bounded["values"]) == 100
    assert bounded["values"][0] == {"label": "v000", "count": 101}
    assert bounded["otherCount"] == 1
    assert bounded["distinct"] == 101


def test_single_value_aggregate_facets_are_omitted(tmp_path: Path) -> None:
    data = _global_data(tmp_path)
    files = build_scope_views(data, "africa", partition_size=1)
    manifest = _json(files, "views/evidence_manifest.json")
    facets = _json(files, "views/evidence_bundle/" + manifest["bundleVersion"] + "/facets.json")
    assert facets["values"] == {}
    assert all(
        not part["postings"]
        for part in (_json(files, "views/" + item["file"]) for item in facets["partitions"])
    )


def test_cli_writes_selected_scopes_and_merges_shared_records(tmp_path: Path, monkeypatch) -> None:
    data = _global_data(tmp_path)
    output = tmp_path / "out"
    shared_shard = hashlib.sha256(b"W0").hexdigest()[:2]
    retained_id = next(
        candidate
        for number in range(1000)
        if (candidate := f"OLD{number}")
        and hashlib.sha256(candidate.encode()).hexdigest()[:2] == shared_shard
    )
    retained_body = (
        json.dumps(
            {
                "schema": "shared-work-details-v1",
                "records": {retained_id: {"work_id": retained_id, "title": "Retained"}},
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        + b"\n"
    )
    retained_file = (
        output
        / f"shared/works/{shared_shard}.{hashlib.sha256(retained_body).hexdigest()[:16]}.json"
    )
    retained_file.parent.mkdir(parents=True)
    retained_file.write_bytes(retained_body)
    old_map = {
        "schema": "shared-works-map-v1",
        "shards": {shared_shard: retained_file.relative_to(output).as_posix()},
    }
    (output / "asia/views").mkdir(parents=True)
    (output / "asia/views/shared_works.json").write_text(
        json.dumps(old_map, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    old_map_bytes = (output / "asia/views/shared_works.json").read_bytes()
    writes: list[Path] = []
    original_write = scope_builder.write_scope_views

    def tracking_write(root, payload):
        writes.extend(Path(key) for key in payload)
        original_write(root, payload)

    monkeypatch.setattr(scope_builder, "write_scope_views", tracking_write)
    assert (
        main(
            [
                "--global-data",
                str(data),
                "--out",
                str(output),
                "--countries",
                str(tmp_path / "missing-countries.json"),
                "--scope",
                "africa",
                "--scope",
                "north-america",
            ]
        )
        == 0
    )
    assert json.loads((output / "africa/membership.json").read_bytes())["workIds"] == ["W0"]
    assert (output / "north-america/views/evidence_core.json").is_file()
    shard_map = json.loads((output / "africa/views/shared_works.json").read_bytes())
    assert shard_map["schema"] == "shared-works-map-v1"
    assert shard_map["shards"][shared_shard].startswith(f"shared/works/{shared_shard}.")
    assert (output / "north-america/views/shared_works.json").is_file()
    assert (output / "asia/views/shared_works.json").read_bytes() == old_map_bytes
    merged_file = output / shard_map["shards"][shared_shard]
    shared = json.loads(merged_file.read_bytes())
    assert list(shared["records"]) == sorted(["W0", retained_id])
    assert retained_file.is_file()  # Old content-addressed objects are retained.
    assert writes.index(Path(shard_map["shards"][shared_shard])) < writes.index(
        Path("africa/views/shared_works.json")
    )


def test_title_partitions_cover_every_work_once_and_nest_in_core_partitions(
    tmp_path: Path,
) -> None:
    files = build_scope_views(_global_data(tmp_path), "world", partition_size=8)
    manifest = _json(files, "views/evidence_manifest.json")
    bundle = manifest["bundleVersion"]
    titles = _json(files, f"views/evidence_bundle/{bundle}/titles.json")
    spans = [(part["start"], part["end"]) for part in titles["partitions"]]
    assert spans[0][0] == 0 and spans[-1][1] == titles["count"] == manifest["count"]
    assert all(left[1] == right[0] for left, right in zip(spans, spans[1:], strict=False))
    core = [(part["start"], part["end"]) for part in manifest["partitions"]]
    assert all(any(lo <= start and end <= hi for lo, hi in core) for start, end in spans)
    total = 0
    for part in titles["partitions"]:
        body = _json(files, f"views/{part['file']}")
        assert len(body["titles"]) == part["end"] - part["start"]
        total += len(body["titles"])
    assert total == manifest["count"]


def test_zero_row_scope_writes_a_complete_empty_payload(tmp_path: Path) -> None:
    data = _global_data(tmp_path)
    oceania = build_scope_views(data, "oceania", partition_size=2)
    assert _json(oceania, "membership.json")["workIds"] == []
    for name in (
        "views/evidence_manifest.json",
        "views/evidence_core.json",
        "views/authors_index.json",
        "views/authors_summary.json",
        "views/institutions_index.json",
        "views/institutions_summary.json",
        "topics_timeseries.json",
        "topic_bursts.json",
    ):
        assert Path(name) in oceania, name
    assert _json(oceania, "views/evidence_manifest.json")["count"] == 0
    assert _json(oceania, "views/evidence_manifest.json")["partitions"] == []
    assert _json(oceania, "views/evidence_core.json")["count"] == 0
    assert _json(oceania, "views/authors_index.json")["count"] == 0
    assert oceania == build_scope_views(data, "oceania", partition_size=2)


def test_abstracts_tag_works_but_never_reach_the_payload(tmp_path: Path) -> None:
    data = _global_data(tmp_path)
    sentinel = "SENTINEL-PRIVATE-ABSTRACT microplastics in the gut"
    raw = pq.read_table(data / "work_raw_fields.parquet").to_pylist()
    for row in raw:
        row["abstract"] = f"{sentinel} {row['work_id']}"
    pq.write_table(
        pa.Table.from_pylist(raw, schema=global_partition.WORK_RAW_FIELDS_SCHEMA),
        data / "work_raw_fields.parquet",
    )
    world = build_scope_views(data, "world", partition_size=2)
    assert _json(world, "membership.json")["workIds"]

    def keys(value):
        if isinstance(value, dict):
            for key, item in value.items():
                yield key
                yield from keys(item)
        elif isinstance(value, list):
            for item in value:
                yield from keys(item)

    for path, body in world.items():
        assert b"SENTINEL-PRIVATE-ABSTRACT" not in body, path
        assert not {k for k in keys(json.loads(body)) if "abstract" in k.lower()}, path
