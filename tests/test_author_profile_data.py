from __future__ import annotations

import json
from decimal import Decimal

from atlas.build.region_export import INDEX_AUTHOR_KEYS, _author_files
from atlas.ingest import author_metrics


def test_batch_fetch_retains_counts_by_year_in_cache(tmp_path):
    logger = type("Logger", (), {"request_metrics": []})()
    budget = type(
        "Budget",
        (),
        {
            "cost_per_credit_usd": Decimal("0.0001"),
            "reserve_error": lambda self, **kwargs: None,
        },
    )()

    def request(_url, *, logger):
        logger.request_metrics.append({"credits": 1})
        return {
            "results": [
                {
                    "id": "https://openalex.org/A1",
                    "summary_stats": {"h_index": 3},
                    "cited_by_count": 8,
                    "counts_by_year": [
                        {"year": 2024, "cited_by_count": 19},
                        {"year": 2021, "cited_by_count": 6},
                    ],
                }
            ]
        }

    cache, _credits = author_metrics.fetch_author_metrics(
        ["A1"], {}, request_json=request, logger=logger, budget=budget, fetched_at="2026-12-10"
    )
    path = tmp_path / "metrics.json"
    author_metrics.write_cache(path, cache, "2026-12-10", schema=author_metrics.SCHEMA)

    assert author_metrics.read_cache(path)["A1"]["counts_by_year"] == [
        {"year": 2021, "cited_by_count": 6},
        {"year": 2024, "cited_by_count": 19},
    ]


def test_old_metric_cache_rows_load_without_counts_by_year(tmp_path):
    path = tmp_path / "metrics.json"
    path.write_text(
        json.dumps(
            {
                "schema": author_metrics.LEGACY_SCHEMA,
                "authors": {
                    "A1": {
                        "h_index": 3,
                        "cited_by_count": 8,
                        "fetched_at": "2026-12-10",
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    assert author_metrics.read_cache(path)["A1"] == {
        "h_index": 3,
        "cited_by_count": 8,
        "fetched_at": "2026-12-10",
    }


def test_region_author_files_use_cached_series_and_own_authorship_years():
    row = dict.fromkeys(INDEX_AUTHOR_KEYS)
    row.update(author_id="A1", first_year=2020, work_ids=["W1", "W2"])
    fields = {
        "abstract": None,
        "author_ids": ["A1", "A2"],
        "author_names": ["One", "Two"],
        "ca_any_author": None,
        "ca_led": None,
        "cited_by_count": 4,
        "doi": None,
        "domain_tags": [],
        "facet_tags": [],
        "institution_ids": [],
        "journal": None,
        "oa_url": None,
        "plastic_related": None,
        "title": "Work",
        "work_id": None,
        "year": None,
    }
    full_work = {
        wid: {**fields, "work_id": wid, "year": year} for wid, year in (("W1", 2024), ("W2", 2020))
    }
    rows_by_work = {
        "W1": [
            {"author_id": "A1", "institution_id": "I1"},
            {"author_id": "A2", "institution_id": "I2"},
        ],
        "W2": [{"author_id": "A1", "institution_id": "I1"}],
    }
    files = _author_files(
        [row],
        full_work,
        rows_by_work,
        {"W1": [("A1", "One"), ("A2", "Two")], "W2": [("A1", "One")]},
        {"I1": "Own institution", "I2": "Coauthor institution"},
        author_metrics={
            "A1": {
                "counts_by_year": [
                    {"year": 2024, "cited_by_count": 19},
                    {"year": 2021, "cited_by_count": 6},
                ]
            }
        },
        current_year=2024,
    )

    author = files["A1"]["author"]
    assert author["citations_by_year"] == [
        {"year": year, "all": count, "plastic": None}
        for year, count in ((2020, 0), (2021, 6), (2022, 0), (2023, 0), (2024, 19))
    ]
    assert author["affiliation_history"] == [
        {"id": "I1", "name": "Own institution", "years": [2020, 2024]}
    ]


def test_region_author_files_keep_unknown_series_empty():
    row = dict.fromkeys(INDEX_AUTHOR_KEYS)
    row.update(author_id="A1", first_year=2020, work_ids=[])
    author = _author_files([row], {}, {}, {}, {}, current_year=2024)["A1"]["author"]
    assert author["citations_by_year"] == []
