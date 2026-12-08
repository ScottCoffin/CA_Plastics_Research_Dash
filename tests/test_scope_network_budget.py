from __future__ import annotations

import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from atlas.build import network as network_module
from atlas.build import scope_budget as budget_module
from atlas.build.network import build_aggregate_network, select_nodes
from atlas.build.scope_budget import check_region, first_data_paths, measure


def _graph_fixture(size: int = 4) -> tuple[dict, list[dict], list[dict]]:
    member = {
        "schema": "scope-membership-v1",
        "scope": "africa",
        "workIds": [f"W{i}" for i in range(size)],
        "authorBasis": "affiliation-rows",
    }
    works = [
        {"work_id": f"W{i}", "publication_year": 2020 + i, "primary_topic_name": "plastic"}
        for i in range(size)
    ]
    authorships = []
    for i in range(size):
        authorships.extend(
            [
                {"work_id": f"W{i}", "author_id": f"A{i}"},
                {"work_id": f"W{i}", "author_id": f"A{i + 1}"},
            ]
        )
    records = [
        {"author_id": f"A{i}", "name": f"Author {i}", "cited_by_count": i} for i in range(size + 1)
    ]
    return member, works, authorships, records


def test_aggregate_network_is_bounded_and_deterministic() -> None:
    member, works, authorships, records = _graph_fixture()
    authorships[0]["institution_id"] = "I1"
    authorships[0]["institution_name"] = "Institute"
    institutions = [{"inst_id": "I1", "name": "Institute", "atlas_type": "education"}]
    first = build_aggregate_network(member, works, authorships, records, institutions)
    second = build_aggregate_network(member, works, authorships, records, institutions)
    assert first == second
    assert len(first["nodes"]) <= 400
    assert len(first["edges"]) <= 10_000
    assert first["method"]["node_rank"]
    assert first["generated_at"] == ""
    author_zero = next(node for node in first["nodes"] if node["id"] == "A0")
    assert author_zero["institution_ids"] == ["I1"]
    assert author_zero["institutions"] == ["Institute"]


def test_node_selection_at_and_over_cap_keeps_rank_ties_stable() -> None:
    authors = [
        {"author_id": f"A{i:03}", "ca_plastic_works_count": 1, "plastic_citations": 0}
        for i in range(401)
    ]
    works = [
        {"plastic_related": True, "year": 2020, "author_ids": ["A000", f"A{i:03}"]}
        for i in range(1, 401)
    ]
    assert len(select_nodes(authors, works, cap=400)) == 400
    assert select_nodes(authors, works, cap=400) == [f"A{i:03}" for i in range(400)]


def test_edge_cap_and_weight_tie_pruning() -> None:
    payload = {
        "method": {},
        "edges": [
            {"source": "a", "target": f"{i:05}", "weight": 1.0, "years": {}} for i in range(5)
        ],
    }
    result = network_module._bounded_payload(
        payload, edge_cap=3, raw_limit=100_000, gzip_limit=100_000
    )
    assert [(e["source"], e["target"]) for e in result["edges"]] == [
        ("a", "00002"),
        ("a", "00003"),
        ("a", "00004"),
    ]
    assert "Removed 2" in result["method"]["pruning"]


def test_byte_caps_prune_lowest_weights_deterministically() -> None:
    edges = [
        {"source": "a", "target": f"{i:03}", "weight": float(i + 1), "years": {"2020": 1}}
        for i in range(10)
    ]
    payload = {"method": {}, "nodes": [], "edges": edges}
    generous = network_module._compact_json(payload)
    cap = len(generous) - 180
    limited = network_module._bounded_payload(
        {"method": {}, "nodes": [], "edges": edges.copy()},
        edge_cap=10,
        raw_limit=cap,
        gzip_limit=10_000,
    )
    assert len(network_module._compact_json(limited)) <= cap
    assert len(limited["edges"]) < len(edges)
    assert limited["edges"] == sorted(limited["edges"], key=lambda e: (e["source"], e["target"]))
    assert "lowest-weight" in limited["method"]["pruning"]


def test_gzip_byte_cap_prunes_edges() -> None:
    edges = [
        {"source": "a", "target": f"{i:03}", "weight": float(i + 1), "years": {"2020": i}}
        for i in range(10)
    ]
    original = network_module._compact_json({"method": {}, "nodes": [], "edges": edges})
    gzip_cap = len(gzip.compress(original, compresslevel=9, mtime=0)) - 10
    bounded = network_module._bounded_payload(
        {"method": {}, "nodes": [], "edges": edges.copy()},
        edge_cap=10,
        raw_limit=10_000,
        gzip_limit=gzip_cap,
    )
    encoded = network_module._compact_json(bounded)
    assert len(bounded["edges"]) < len(edges)
    assert len(gzip.compress(encoded, compresslevel=9, mtime=0)) <= gzip_cap


def _write_opening_fixture(root: Path, slug: str) -> None:
    folder = root / slug
    views = folder / "views"
    (views / "authors_pages").mkdir(parents=True)
    (views / "institutions_pages").mkdir(parents=True)
    (views / "evidence_detail").mkdir(parents=True)
    (views / "evidence_bundle" / "v1").mkdir(parents=True)
    (folder / "region.json").write_bytes(b"{}\n")
    (root / "regions.json").write_bytes(b"[]\n")
    (views / "network.json").write_bytes(b"{}\n")
    for name, first_page in (("authors", "[]\n"), ("institutions", "[]\n")):
        (views / f"{name}_summary.json").write_bytes(b"{}\n")
        (views / f"{name}_pages").mkdir(exist_ok=True)
        (views / f"{name}_pages/1.json").write_bytes(first_page.encode())
        (views / f"{name}_index.json").write_bytes(b"{}\n")
    (views / "evidence_manifest.json").write_text(
        json.dumps(
            {
                "schema": "evidence-manifest-v1",
                "count": 1,
                "partitionSize": 25000,
                "partitions": [],
                "generation": "g1",
                "bundleVersion": "v1",
            }
        ),
        encoding="utf-8",
    )
    (views / "evidence_core.json").write_bytes(b"{}\n")
    (views / "evidence_facet_counts.json").write_bytes(b"{}\n")
    (views / "evidence_bundle/v1/facets.json").write_bytes(b"{}\n")
    (views / "evidence_bundle/v1/facets.bin").write_bytes(b"\0")
    (views / "evidence_detail/1.json").write_bytes(b"{}\n")


@pytest.mark.parametrize(
    "slug", ["world", "africa", "asia", "europe", "north-america", "south-america", "oceania"]
)
def test_all_scope_opening_request_sets(slug: str, tmp_path: Path) -> None:
    _write_opening_fixture(tmp_path, slug)
    folder, views = tmp_path / slug, tmp_path / slug / "views"
    expected = {
        "overview": [folder / "region.json", tmp_path / "regions.json"],
        "network": [views / "network.json"],
        "evidence": [
            views / "evidence_manifest.json",
            views / "evidence_core.json",
            views / "evidence_facet_counts.json",
            views / "evidence_detail/1.json",
        ],
        "authors": [
            views / "authors_summary.json",
            views / "authors_pages/1.json",
            views / "authors_index.json",
        ],
        "institutions": [
            views / "institutions_summary.json",
            views / "institutions_pages/1.json",
            views / "institutions_index.json",
        ],
    }
    for view, paths in expected.items():
        assert first_data_paths(folder, view, views) == paths
        assert all(path.is_file() for path in paths)
    results = check_region(
        folder,
        slug,
        views_dir=views,
        aggregate=True,
        registry_path=tmp_path / "regions.json",
        require_evidence=True,
    )
    assert [result.view for result in results] == [
        "overview",
        "network",
        "authors",
        "institutions",
        "evidence",
        "on-demand",
    ]
    assert all(result.status == "pass" for result in results)


def test_gzip_measurement_is_reproducible_and_missing_files_fail(tmp_path: Path) -> None:
    _write_opening_fixture(tmp_path, "africa")
    path = tmp_path / "africa/views/network.json"
    expected = len(gzip.compress(path.read_bytes(), compresslevel=9, mtime=0))
    assert measure([path]) == measure([path]) == (len(path.read_bytes()), expected)
    path.unlink()
    result = check_region(tmp_path / "africa", "africa", aggregate=True)[1]
    assert result.status == "fail" and "network.json" in result.reason


def test_aggregate_checker_cli_uses_scope_layout(tmp_path: Path) -> None:
    _write_opening_fixture(tmp_path, "africa")
    script = Path(__file__).resolve().parents[1] / "scripts/check_scope_payload_budget.py"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    result = subprocess.run(
        [
            sys.executable,
            str(script),
            "--views-root",
            str(tmp_path),
            "--scope",
            "africa",
            "--require-evidence",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "africa overview:" in result.stdout
    assert "africa network:" in result.stdout


def test_raw_and_gzip_limits_are_inclusive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_opening_fixture(tmp_path, "africa")
    folder, views = tmp_path / "africa", tmp_path / "africa/views"
    paths = first_data_paths(folder, "network", views)
    raw, compressed = measure(paths)
    monkeypatch.setattr(budget_module, "RAW_LIMIT", raw)
    monkeypatch.setattr(budget_module, "GZIP_LIMIT", compressed)
    assert check_region(folder, "africa", views_dir=views, aggregate=True)[1].status == "pass"
    monkeypatch.setattr(budget_module, "RAW_LIMIT", raw - 1)
    assert check_region(folder, "africa", views_dir=views, aggregate=True)[1].status == "fail"
    monkeypatch.setattr(budget_module, "RAW_LIMIT", raw)
    monkeypatch.setattr(budget_module, "GZIP_LIMIT", compressed - 1)
    assert check_region(folder, "africa", views_dir=views, aggregate=True)[1].status == "fail"


def test_on_demand_per_file_budget_fails_with_largest_offender(tmp_path: Path) -> None:
    _write_opening_fixture(tmp_path, "africa")
    oversized = tmp_path / "africa/views/evidence_bundle/v1/titles/000000-000001.json"
    oversized.parent.mkdir(parents=True)
    oversized.write_bytes(b"x" * (budget_module.RAW_LIMIT + 1))
    result = next(
        item
        for item in check_region(
            tmp_path / "africa", "africa", aggregate=True, require_evidence=True
        )
        if item.view == "on-demand"
    )
    assert result.status == "fail"
    assert "titles/000000-000001.json" in result.reason
    assert result.raw > budget_module.RAW_LIMIT


def test_byte_cap_pruning_removes_the_minimum_and_reports_it() -> None:
    edges = [
        {"source": "a", "target": f"{i:03}", "weight": float(i + 1), "years": {"2020": 1}}
        for i in range(40)
    ]
    full = len(network_module._compact_json({"method": {}, "nodes": [], "edges": edges}))
    limited = network_module._bounded_payload(
        {"method": {}, "nodes": [], "edges": edges.copy()},
        edge_cap=40,
        raw_limit=full - 200,
        gzip_limit=100_000,
    )
    kept = len(limited["edges"])
    removed = len(edges) - kept
    # The heaviest edges survive, and keeping one more would break the cap.
    assert {e["target"] for e in limited["edges"]} == {e["target"] for e in edges[removed:]}
    one_more = {"method": {}, "nodes": [], "edges": edges[removed - 1 :]}
    one_more["method"]["pruning"] = limited["method"]["pruning"]
    assert len(network_module._compact_json(one_more)) > full - 200
    assert limited["method"]["pruning"].startswith(f"Removed {removed} ")


def test_country_views_root_keeps_slug_folder_layout(tmp_path: Path) -> None:
    script = Path(__file__).resolve().parents[1] / "scripts/check_scope_payload_budget.py"
    views = tmp_path / "views_root" / "kenya"
    views.mkdir(parents=True)
    for name in ("authors", "institutions"):
        (views / f"{name}_summary.json").write_text("{}\n", encoding="utf-8")
        (views / f"{name}_index.json").write_text("{}\n", encoding="utf-8")
        (views / f"{name}_pages").mkdir()
        (views / f"{name}_pages/1.json").write_text("[]\n", encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
    result = subprocess.run(
        [
            sys.executable,
            str(script),
            "--region",
            "kenya",
            "--views-root",
            str(tmp_path / "views_root"),
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert "authors" in result.stdout
    assert "missing required files" not in result.stdout
