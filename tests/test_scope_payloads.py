from __future__ import annotations

import base64
import gzip
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from atlas.build import scope_budget
from atlas.build.scope_payloads import (
    AUTHOR_PAGE_SIZE,
    AUTHOR_SORT_FIELDS,
    _pack_posting,
    build_scope_payloads,
    expected_scope_files,
    sync_scope_payloads,
)
from atlas.publish.r2 import PublishError
from atlas.publish.region_r2 import REQUIRED_FILES, build_manifest
from scripts import check_scope_payload_budget as budget
from scripts import publish_region_r2

ROOT = Path(__file__).resolve().parents[1]


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def region(tmp_path: Path) -> Path:
    folder = tmp_path / "site/data/california"
    authors = [
        {
            "author_id": f"A{n:03}",
            "name": f"Author {n:03}",
            "work_ids": ["W1"] if n else ["W2"],
            "institution_ids": ["I2"] if n else ["I1"],
            "plastic_citations": n,
            "rising_score": -n,
            "current_in_ca": bool(n),
            "early_career": not n,
        }
        for n in range(AUTHOR_PAGE_SIZE + 2)
    ]
    works = [
        {
            "work_id": "W1",
            "title": "Never copied to a list row",
            "year": 2021,
            "plastic_related": True,
            "institution_ids": ["I2", "I2"],
            "domain_tags": ["air", "air"],
            "facet_tags": ["matrix:air"],
        },
        {
            "work_id": "W2",
            "year": 2017,
            "plastic_related": None,
            "screening_status": "unscreened_query_hit",
            "institution_ids": ["I1"],
            "ca_led": True,
        },
        {
            "work_id": "W3",
            "year": 2019,
            "plastic_related": False,
            "screening_status": "unscreened_query_hit",
            "institution_ids": ["I3"],
        },
    ]
    _write(folder / "index.json", {"authors": authors, "works": works})
    _write(folder / "works_detail.json", {"works": [{"work_id": "W1", "is_oa": True}]})
    _write(
        folder / "institutions.json",
        {
            "institutions": [
                {
                    "inst_id": f"I{n}",
                    "name": f"Institution {n}",
                    "atlas_type": "education",
                    "ca_flag": n == 2,
                }
                for n in range(1, 4)
            ]
        },
    )
    return folder


def test_deterministic_pages_counts_and_publish_manifest(region: Path) -> None:
    files = build_scope_payloads(region, "california")
    assert files == build_scope_payloads(region, "california")
    output = region / "views"
    assert sync_scope_payloads(output, files, check=True)
    assert not output.exists()
    assert len(sync_scope_payloads(output, files, check=False)) == len(files)
    assert not sync_scope_payloads(output, files, check=True)
    stale = output / "authors_pages/3.json"
    stale.write_text("[]", encoding="utf-8")
    assert sync_scope_payloads(output, files, check=True) == [Path("authors_pages/3.json")]
    assert stale.exists()
    sync_scope_payloads(output, files, check=False)
    assert not stale.exists()

    def read(name: str):
        return json.loads(files[Path(name)])

    authors = read("authors_summary.json")
    assert authors["count"] == AUTHOR_PAGE_SIZE + 2
    assert authors["careerDataCount"] == AUTHOR_PAGE_SIZE + 2
    assert authors["facetCounts"]["oa"] == {"oa": AUTHOR_PAGE_SIZE + 1, "closed": 1}
    assert authors["facetCounts"]["tag"]["matrix:air"] == AUTHOR_PAGE_SIZE + 1
    page = read("authors_pages/1.json")
    assert len(page) == AUTHOR_PAGE_SIZE
    assert page[0]["author_id"] == authors["top"][0]["author_id"] == "A037"
    assert page[0]["topicWeights"] == [["air", 1]]
    assert "work_ids" not in page[0] and "works" not in page[0]
    assert len(read("authors_pages/2.json")) == 2
    institutions = read("institutions_summary.json")
    assert institutions["count"] == 2
    assert institutions["unscreened"]
    assert [row["taggedCount"] for row in read("institutions_pages/1.json")] == [1, 1]

    for key in REQUIRED_FILES:
        if not (region / key).exists():
            _write(region / key, {})
    manifest = build_manifest(region, "california")
    for view in ("authors", "institutions"):
        expected = expected_scope_files(view, read(f"{view}_summary.json"))
        assert {f"views/{key}" for key in expected} <= manifest.objects.keys()
    assert base64.b64decode(_pack_posting([0, 127, 255, 256])) == bytes([0, 127, 128, 1, 1])


def test_scope_index_runtime_matches_filters_and_sort(region: Path) -> None:
    files = build_scope_payloads(region, "california")
    paths = ("authors_summary.json", "authors_index.json", "authors_search.json")
    data = [json.loads(files[Path(path)]) for path in paths]
    model = (ROOT / "framework/src/components/experts_model.js").as_uri()
    script = """
import assert from "node:assert/strict";
const {scopedAuthorOrdinals, scopedAuthorDirectory, decodeScopePosting, defaultFilters}
  = await import(process.argv[1]);
const [summary, index, rows] = JSON.parse(process.argv[2]);
const directory = scopedAuthorDirectory(rows);
const authors = (overrides) => scopedAuthorOrdinals(
  summary, index, {...defaultFilters(), ...overrides}, directory, null
).map((ordinal) => directory.authors[ordinal].author_id);
assert.deepEqual([...decodeScopePosting("AH+AAQE=")], [0, 127, 255, 256]);
assert.deepEqual(authors({institution: "I1", early: true, now: "outside", oa: "closed",
  caBasis: "ca-led", yearTo: "2017"}), ["A000"]);
assert.deepEqual(authors({tag: "matrix:air", yearFrom: "2022"}), []);
assert.deepEqual(authors({tag: "constructor"}), []);
assert.deepEqual(authors({tag: "air", yearTo: "invalid"}), []);
assert.deepEqual(authors({tag: "matrix:air", search: "a001", oa: "oa"}), ["A001"]);
assert.deepEqual(authors({sort: "rising"}).slice(0, 2), ["A000", "A001"]);
assert.equal(authors({})[0], "A037");
"""
    subprocess.run(
        ["node", "--input-type=module", "-e", script, model, json.dumps(data)],
        cwd=ROOT,
        check=True,
    )


@pytest.mark.parametrize("limit", ["RAW_LIMIT", "GZIP_LIMIT", "SUMMARY_LIMIT"])
def test_scope_budget_reports_and_rejects_oversize(
    region: Path, capsys, monkeypatch, limit: str
) -> None:
    files = build_scope_payloads(region, "california")
    output = region / "views"
    sync_scope_payloads(output, files, check=False)
    args = ["--region", "california", "--root", str(region.parents[2])]
    assert budget.main(args) == 0
    assert capsys.readouterr().out.count("(PASS)") == 2

    first = [
        key
        for key in files
        if key.as_posix()
        in expected_scope_files("authors", {"schema": 1, "count": 1, "pageSize": AUTHOR_PAGE_SIZE})
        and key.name != "authors_search.json"
    ]
    total_raw, total_gzip = scope_budget.measure([output / key for key in first])
    assert total_raw == sum(len(files[key]) for key in first)
    assert total_gzip == sum(len(gzip.compress(files[key], mtime=0)) for key in first)
    monkeypatch.setattr(scope_budget, limit, 1)
    assert budget.main(args) == 1
    assert capsys.readouterr().out.count("(FAIL)") == 2


def test_region_search_rows_carry_every_sort_metric(region: Path) -> None:
    files = build_scope_payloads(region, "australia")
    summary = json.loads(files[Path("authors_summary.json")])
    assert summary["defaultSort"] == "ca_works"
    rows = json.loads(files[Path("authors_search.json")])
    assert rows and {len(row) for row in rows} == {5 + len(AUTHOR_SORT_FIELDS)}


def test_publish_refuses_stale_views_and_skips_legacy_exports(region: Path) -> None:
    sync_scope_payloads(region / "views", build_scope_payloads(region, "california"), check=False)
    publish_region_r2._check_scope_views(region, "california")
    index = json.loads((region / "index.json").read_text(encoding="utf-8"))
    index["authors"][0]["name"] = "Renamed After Build"
    (region / "index.json").write_text(json.dumps(index), encoding="utf-8")
    with pytest.raises(PublishError, match="Stale views for california.*build_scope_payloads"):
        publish_region_r2._check_scope_views(region, "california")
    shutil.rmtree(region / "views")
    publish_region_r2._check_scope_views(region, "california")
