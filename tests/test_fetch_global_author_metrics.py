from __future__ import annotations

import json
from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq

from atlas.ingest import author_metrics
from scripts import fetch_global_author_metrics as fetcher


def _partition(path):
    path.mkdir()
    pq.write_table(
        pa.table(
            {
                "work_id": ["W1", "W2", "W3", "W4", "W1"],
                "author_id": ["A001", "A001", "A001", "A002", "A003"],
            }
        ),
        path / "authorships.parquet",
    )
    return path


def test_min_works_selection_and_trial_limit(tmp_path):
    part = _partition(tmp_path / "global")
    assert fetcher.global_author_ids(part) == ["A001"]
    assert fetcher.global_author_ids(part, min_works=1) == ["A001", "A002", "A003"]


def test_global_output_reuses_fresh_region_cache(tmp_path, monkeypatch):
    part = _partition(tmp_path / "global")
    region = tmp_path / "region.json"
    output = tmp_path / "global.json"
    author_metrics.write_cache(
        region,
        {"A001": {"h_index": 8, "cited_by_count": 99, "fetched_at": "2026-11-28"}},
        "2026-11-28",
        schema=author_metrics.LEGACY_SCHEMA,
    )
    monkeypatch.setattr(
        fetcher, "load_openalex_key", lambda: (_ for _ in ()).throw(AssertionError())
    )
    assert (
        fetcher.main(
            ["--partition", str(part), "--region-cache", str(region), "--output", str(output)]
        )
        == 0
    )
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["schema"] == "author-metrics-v1"
    assert payload["authors"]["A001"]["cited_by_count"] == 99


def test_offline_creates_empty_cache_without_network(tmp_path, monkeypatch):
    part = _partition(tmp_path / "global")
    output = tmp_path / "out.json"
    monkeypatch.setattr(
        fetcher, "load_openalex_key", lambda: (_ for _ in ()).throw(AssertionError())
    )
    args = ["--partition", str(part), "--output", str(output), "--offline"]
    args += ["--region-cache", str(tmp_path / "no_region_cache.json")]
    assert fetcher.main(args) == 0
    assert json.loads(output.read_text())["authors"] == {}


def test_budget_stop_preserves_rows(monkeypatch):
    calls = []
    logger = type("Logger", (), {"request_metrics": []})()
    budget = type(
        "Budget",
        (),
        {
            "cost_per_credit_usd": Decimal(".0001"),
            "reserve_error": lambda self, **kw: "budget closed",
        },
    )()
    try:
        author_metrics.fetch_author_metrics(
            ["A001"],
            {},
            request_json=lambda *a, **kw: calls.append(a),
            logger=logger,
            budget=budget,
            fetched_at="2026-11-28",
        )
    except author_metrics.Stop as exc:
        assert "budget" in str(exc)
    else:
        raise AssertionError("budget stop was not raised")
    assert calls == []
