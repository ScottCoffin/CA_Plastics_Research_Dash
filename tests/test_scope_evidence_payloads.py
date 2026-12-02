from __future__ import annotations

import json
from pathlib import Path

import pytest

from atlas.build.scope_payloads import (
    DETAIL_PAGE_SIZE,
    EVIDENCE_CORE,
    EVIDENCE_DETAIL_DIR,
    build_scope_payloads,
    expected_evidence_files,
    sync_scope_payloads,
)
from atlas.publish.r2 import PublishError
from atlas.publish.region_r2 import REQUIRED_FILES, build_manifest
from scripts import publish_region_r2


def _write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _region(folder: Path, works: list[dict], work_ids: list[str] | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    _write(
        folder / "index.json",
        {
            "authors": [
                {"author_id": "A1", "name": "A"},
                {"author_id": "A2", "name": "Twin"},
                {"author_id": "A3", "name": "Twin"},
            ],
            "works": [],
        },
    )
    _write(folder / "bundle/facets.json", {"topic": []})
    (folder / "bundle/facets.bin").write_bytes(b"BMF1")
    _write(folder / "institutions.json", {"institutions": []})
    _write(folder / "works_detail.json", {"works": works})
    _write(
        folder / "bundle/works_index.json",
        {
            "schema": 1,
            "titles": [f"T {row['work_id']}" for row in works],
            "work_ids": work_ids or [row["work_id"] for row in works],
            "years": [],
        },
    )
    return folder


def test_evidence_core_and_shards_contract_and_determinism(tmp_path: Path) -> None:
    works = []
    for number in range(102):
        work_id = f"W{number:03}"
        works.append(
            {
                "work_id": work_id,
                "title": f"Title {number}",
                "authors": ["A"] if number else [],
                "doi": "" if number == 0 else f"10.1/{number}",
                "oa_url": None,
                "year": 2024,
                "pub_date": "2024-01-01"
                if number < 2
                else ("" if number == 101 else f"2023-{(number % 12) + 1:02}-01"),
                "cited_by_count": number,
                "author_count": 1,
                "journal": "Alpha" if number < 2 else ("Beta" if number < 4 else ""),
                "type": "article" if number % 2 else None,
                "first_seen": "query" if number == 0 else "",
                "facet_tags": ["matrix:x"] if number % 2 else [],
                "domain_tags": ["topic:y", "matrix:x"] if number == 1 else [],
                "is_oa": True if number == 0 else False if number == 1 else None,
                "has_abstract": number == 0,
                "ca_led": number == 0,
                "plastic_related": True if number == 0 else False if number == 1 else None,
            }
        )
    work_ids = [works[1]["work_id"], works[0]["work_id"], *[row["work_id"] for row in works[2:]]]
    folder = _region(tmp_path / "source", works, work_ids)
    files = build_scope_payloads(folder, "kenya")
    assert files == build_scope_payloads(folder, "kenya")
    core = json.loads(files[Path(EVIDENCE_CORE)])
    assert core["schema"] == "evidence-core-v1"
    assert core["count"] == len(works)
    assert core["detailPageSize"] == DETAIL_PAGE_SIZE
    assert core["detailPages"] == 2
    assert core["work_id"] == work_ids
    assert core["lists"] == {
        "journal": ["Alpha", "Beta"],
        "type": ["article"],
        "tag": ["matrix:x", "topic:y"],
        "first_seen": ["query"],
    }
    assert core["journal"][:4] == [0, 0, 1, 1]
    assert core["type"][:2] == [0, -1]
    assert core["first_seen"][:2] == [-1, 0]
    assert core["facet_tags"][:2] == [[0], []]
    assert core["domain_tags"][0] == [0, 1]
    assert core["flags"][:2] == [34, 29]
    assert core["pub_date"][:2] == [20240101, 20240101]
    assert core["rank"][:2] == [1, 0]
    assert core["rank"][101] == 101

    shards = [json.loads(files[Path(f"{EVIDENCE_DETAIL_DIR}/{page}.json")]) for page in (1, 2)]
    assert [shard["page"] for shard in shards] == [1, 2]
    joined = [row for shard in shards for row in shard["rows"]]
    ranked_ids = [
        work_id
        for _, work_id in sorted(
            (rank, work_id) for work_id, rank in zip(core["work_id"], core["rank"], strict=True)
        )
    ]
    assert [row["work_id"] for row in joined] == ranked_ids
    assert len(shards[0]["rows"]) == 100 and len(shards[1]["rows"]) == 2
    assert "authors" not in next(row for row in joined if row["work_id"] == "W000")
    assert "doi" not in next(row for row in joined if row["work_id"] == "W000")
    assert "oa_url" not in next(row for row in joined if row["work_id"] == "W000")
    assert expected_evidence_files(core) == {
        EVIDENCE_CORE,
        f"{EVIDENCE_DETAIL_DIR}/1.json",
        f"{EVIDENCE_DETAIL_DIR}/2.json",
        *(
            f"evidence_bundle/{core['bundleVersion']}/{name}"
            for name in ("facets.json", "facets.bin", "titles.json")
        ),
    }


def test_evidence_rejects_mismatched_and_duplicate_ids(tmp_path: Path) -> None:
    work = {"work_id": "W1"}
    folder = _region(tmp_path / "mismatch", [work], ["W2"])
    with pytest.raises(ValueError, match="work_id sets differ"):
        build_scope_payloads(folder, "kenya")

    folder = _region(tmp_path / "duplicate", [work, work])
    with pytest.raises(ValueError, match="duplicate work_ids"):
        build_scope_payloads(folder, "kenya")


def test_california_omits_evidence_even_when_sources_exist(tmp_path: Path) -> None:
    folder = _region(tmp_path / "california", [{"work_id": "W1"}])
    assert not any(
        path.name == EVIDENCE_CORE or EVIDENCE_DETAIL_DIR in path.parts
        for path in build_scope_payloads(folder, "california")
    )


def test_sync_removes_stale_evidence_shards(tmp_path: Path) -> None:
    folder = _region(tmp_path / "source", [{"work_id": "W1"}])
    output = tmp_path / "views"
    files = build_scope_payloads(folder, "kenya")
    sync_scope_payloads(output, files, check=False)
    stale = output / EVIDENCE_DETAIL_DIR / "9.json"
    stale.write_text("{}", encoding="utf-8")
    assert sync_scope_payloads(output, files, check=True) == [Path(EVIDENCE_DETAIL_DIR) / "9.json"]
    sync_scope_payloads(output, files, check=False)
    assert not stale.exists()

    california_files = build_scope_payloads(folder, "california")
    changes = sync_scope_payloads(output, california_files, check=False)
    assert Path(EVIDENCE_CORE) in changes
    assert not (output / EVIDENCE_CORE).exists()
    assert not list((output / EVIDENCE_DETAIL_DIR).glob("*.json"))


def test_publish_refuses_missing_evidence_shard(tmp_path: Path) -> None:
    folder = _region(tmp_path / "kenya", [{"work_id": f"W{i}"} for i in range(101)])
    output = folder / "views"
    sync_scope_payloads(output, build_scope_payloads(folder, "kenya"), check=False)
    for key in REQUIRED_FILES:
        if not (folder / key).exists():
            _write(folder / key, {})
    shard = output / EVIDENCE_DETAIL_DIR / "2.json"
    shard.unlink()
    manifest = build_manifest(folder, "kenya")
    with pytest.raises(
        PublishError, match="Incomplete evidence snapshot for kenya.*evidence_detail/2.json"
    ):
        publish_region_r2._validate_evidence_snapshot(folder, manifest, "kenya")


def test_rank_order_and_generation_are_independent_of_input_order(tmp_path: Path) -> None:
    # Independent reference: newest first, undated last, ties by work id, across shard boundaries.
    dates = ["2021-05-01", "", "2024-12-31", "2021-05-01", "2019-01-01"] * 45
    works = [
        {"work_id": f"W{n:03}", "pub_date": dates[n], "title": f"T{n}"} for n in range(len(dates))
    ]
    folder = _region(tmp_path / "kenya", list(reversed(works)), [row["work_id"] for row in works])
    files = build_scope_payloads(folder, "kenya")
    core = json.loads(files[Path(EVIDENCE_CORE)])
    expected = sorted(
        works,
        key=lambda row: (
            row["pub_date"] == "",
            -int(row["pub_date"].replace("-", "") or 0),
            row["work_id"],
        ),
    )
    shard_ids = [
        row["work_id"]
        for page in range(1, core["detailPages"] + 1)
        for row in json.loads(files[Path(f"{EVIDENCE_DETAIL_DIR}/{page}.json")])["rows"]
    ]
    assert shard_ids == [row["work_id"] for row in expected]
    by_rank = sorted(range(core["count"]), key=lambda pos: core["rank"][pos])
    assert [core["work_id"][pos] for pos in by_rank] == shard_ids
    assert len(core["generation"]) == 16
    works[7]["title"] = "Changed title"
    _write(folder / "works_detail.json", {"works": works})
    changed = json.loads(build_scope_payloads(folder, "kenya")[Path(EVIDENCE_CORE)])
    assert changed["generation"] != core["generation"]


def _published_folder(tmp_path: Path) -> Path:
    folder = _region(tmp_path / "kenya", [{"work_id": f"W{i}"} for i in range(101)])
    sync_scope_payloads(folder / "views", build_scope_payloads(folder, "kenya"), check=False)
    for key in REQUIRED_FILES:
        if not (folder / key).exists():
            _write(folder / key, {})
    return folder


def test_publish_refuses_orphan_and_unexpected_evidence_shards(tmp_path: Path) -> None:
    folder = _published_folder(tmp_path)
    _write(folder / "views" / EVIDENCE_DETAIL_DIR / "9.json", {})
    with pytest.raises(PublishError, match="Unexpected evidence file for kenya.*9.json"):
        publish_region_r2._validate_evidence_snapshot(
            folder, build_manifest(folder, "kenya"), "kenya"
        )
    (folder / "views" / EVIDENCE_CORE).unlink()
    with pytest.raises(PublishError, match="Evidence shards without a core for kenya"):
        publish_region_r2._validate_evidence_snapshot(
            folder, build_manifest(folder, "kenya"), "kenya"
        )
    # The freshness check no longer treats a core-less evidence namespace as a legacy snapshot.
    with pytest.raises(PublishError, match="Stale views for kenya"):
        publish_region_r2._check_scope_views(folder, "kenya")


def test_shards_carry_author_ids_and_core_carries_bundle_version(tmp_path: Path) -> None:
    works = [
        {"work_id": "W1", "authors": ["A", "Twin", "Nobody"]},
        {"work_id": "W2", "authors": ["B"]},
    ]
    folder = _region(tmp_path / "kenya", works)
    files = build_scope_payloads(folder, "kenya")
    rows = json.loads(files[Path(f"{EVIDENCE_DETAIL_DIR}/1.json")])["rows"]
    by_id = {row["work_id"]: row for row in rows}
    # A shared name links to nobody (as in the table); no profile names means no author_ids.
    assert by_id["W1"]["author_ids"] == ["A1", None, None]
    assert "author_ids" not in by_id["W2"]
    core = json.loads(files[Path(EVIDENCE_CORE)])
    version = core["bundleVersion"]
    # This build's positional files sit in the core's immutable bundle folder.
    bundle = {key.as_posix() for key in files if key.parts[0] == "evidence_bundle"}
    assert bundle == {
        f"evidence_bundle/{version}/{name}" for name in ("facets.json", "facets.bin", "titles.json")
    }
    titles = json.loads(files[Path(f"evidence_bundle/{version}/titles.json")])
    assert titles == {"schema": "evidence-titles-v1", "titles": ["T W1", "T W2"]}
    (folder / "bundle/facets.bin").write_bytes(b"BMF1changed")
    assert (
        json.loads(build_scope_payloads(folder, "kenya")[Path(EVIDENCE_CORE)])["bundleVersion"]
        != version
    )


def test_sync_drops_the_old_bundle_folder_locally(tmp_path: Path) -> None:
    folder = _region(tmp_path / "kenya", [{"work_id": "W1"}])
    output = folder / "views"
    sync_scope_payloads(output, build_scope_payloads(folder, "kenya"), check=False)
    old = {path.name for path in (output / "evidence_bundle").iterdir()}
    (folder / "bundle/facets.bin").write_bytes(b"BMF1next")
    sync_scope_payloads(output, build_scope_payloads(folder, "kenya"), check=False)
    new = {path.name for path in (output / "evidence_bundle").iterdir()}
    assert len(old) == len(new) == 1 and old != new
