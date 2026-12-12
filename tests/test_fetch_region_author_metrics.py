from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest

from atlas.ingest import author_metrics
from scripts import fetch_region_author_metrics as fetcher


class FakeLogger:
    def __init__(self):
        self.request_metrics = []


class FakeBudget:
    cost_per_credit_usd = Decimal("0.0001")

    def __init__(self, error=None):
        self.error = error
        self.checks = 0

    def reserve_error(self, **_kwargs):
        self.checks += 1
        return self.error


def _ids(count):
    return [f"A{i:03}" for i in range(count)]


def _request_for(urls, logger, *, malformed=False):
    def request(url, *, logger):
        urls.append(url)
        params = parse_qs(urlsplit(url).query)
        ids = params["filter"][0].removeprefix("openalex:").split("|")
        logger.request_metrics.append({"credits": Decimal(1)})
        results = [
            {
                "id": f"https://openalex.org/{author_id}",
                "summary_stats": {"h_index": 7},
                "cited_by_count": 40,
            }
            for author_id in ids
        ]
        if malformed:
            results += [
                None,
                {"id": "bad"},
                {"id": "https://openalex.org/A999", "summary_stats": []},
            ]
        return {"results": results}

    return request


def test_fetches_205_ids_in_three_batches_and_ignores_malformed_rows():
    ids = _ids(205)
    urls = []
    logger = FakeLogger()
    cache, credits = fetcher.fetch_region_metrics(
        ids,
        {},
        request_json=_request_for(urls, logger, malformed=True),
        logger=logger,
        budget=FakeBudget(),
        fetched_at="2026-11-28",
    )
    assert len(urls) == 3
    assert [len(parse_qs(urlsplit(url).query)["filter"][0].split("|")) for url in urls] == [
        100,
        100,
        5,
    ]
    assert len(cache) == 205
    assert cache["A000"] == {
        "h_index": 7,
        "cited_by_count": 40,
        "fetched_at": "2026-11-28",
        "counts_by_year": [],
    }
    assert credits == Decimal(3)


def test_fresh_cache_is_reused_without_request():
    ids = ["A001"]
    cache = {"A001": {"h_index": 2, "cited_by_count": 9, "fetched_at": "2026-11-01"}}
    called = []
    result, credits = fetcher.fetch_region_metrics(
        ids,
        cache,
        request_json=lambda *_args, **_kwargs: called.append(True),
        logger=FakeLogger(),
        budget=FakeBudget(),
        fetched_at="2026-11-28",
    )
    assert result["A001"]["h_index"] == 2
    assert called == []
    assert credits == 0


def test_offline_mode_keeps_cache_and_does_not_request():
    cache = {"A001": {"h_index": None, "cited_by_count": None, "fetched_at": "2026-01-01"}}
    called = []
    result, credits = fetcher.fetch_region_metrics(
        ["A001", "A002"],
        cache,
        offline=True,
        request_json=lambda *_args, **_kwargs: called.append(True),
    )
    assert result == cache
    assert called == []
    assert credits == 0


def test_credit_cap_stops_before_the_next_batch():
    urls = []
    logger = FakeLogger()
    with pytest.raises(fetcher.Stop, match="max-credits"):
        fetcher.fetch_region_metrics(
            _ids(205),
            {},
            request_json=_request_for(urls, logger),
            logger=logger,
            budget=FakeBudget(),
            max_credits=Decimal(1),
            fetched_at="2026-11-28",
        )
    assert len(urls) == 1


def test_budget_guard_stops_before_request():
    urls = []
    with pytest.raises(fetcher.Stop, match="budget"):
        fetcher.fetch_region_metrics(
            ["A001"],
            {},
            request_json=_request_for(urls, FakeLogger()),
            logger=FakeLogger(),
            budget=FakeBudget("budget closed"),
            fetched_at="2026-11-28",
        )
    assert urls == []


def test_cache_file_rejects_malformed_rows_and_round_trips(tmp_path):
    path = tmp_path / "region_author_metrics.json"
    path.write_text(
        json.dumps(
            {
                "schema": fetcher.SCHEMA,
                "fetched_at": "2026-11-28",
                "authors": {
                    "A001": {
                        "h_index": 5,
                        "cited_by_count": 12,
                        "fetched_at": "2026-11-28",
                        "first_pub_year": 2001,
                        "works_by_year": {"2001": 2},
                        "career_fetched_at": "2026-11-28",
                    },
                    "bad": {"h_index": 2, "cited_by_count": 3, "fetched_at": "2026-11-28"},
                    "A002": {"h_index": 2, "cited_by_count": 3, "fetched_at": "no-date"},
                },
            }
        ),
        encoding="utf-8",
    )
    rows = fetcher.read_cache(path)
    assert list(rows) == ["A001"]
    assert rows["A001"]["first_pub_year"] == 2001
    assert rows["A001"]["works_by_year"] == {"2001": 2}
    fetcher.write_cache(path, rows, "2026-11-28", schema=fetcher.SCHEMA)
    assert fetcher.read_cache(path) == rows


def test_v1_cache_rows_are_read_without_career_data(tmp_path):
    path = tmp_path / "legacy.json"
    path.write_text(
        json.dumps(
            {
                "schema": "region-author-metrics-v1",
                "authors": {
                    "A001": {
                        "h_index": 5,
                        "cited_by_count": 12,
                        "fetched_at": "2026-11-28",
                        "first_pub_year": 2000,
                        "career_fetched_at": "2026-11-28",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    assert "first_pub_year" not in fetcher.read_cache(path)["A001"]


def test_career_fetch_uses_robust_year_and_persists_progress():
    logger = FakeLogger()
    calls = []
    saved = []

    def request(url, *, logger):
        calls.append(url)
        logger.request_metrics.append({"credits": Decimal(1)})
        return {
            "group_by": [
                {"key": "1980", "count": 1},
                {"key": "2010", "count": 2},
                {"key": "2014", "count": 1},
            ]
        }

    cache, credits = fetcher.fetch_region_career_metrics(
        ["A001"],
        {"A001": {"h_index": 8, "cited_by_count": 40, "fetched_at": "2026-11-28"}},
        config={"exclude_types": ["editorial"]},
        request_json=request,
        logger=logger,
        budget=FakeBudget(),
        fetched_at="2026-11-28",
        save=lambda rows, stamp: saved.append((dict(rows), stamp)),
    )
    params = parse_qs(urlsplit(calls[0]).query)
    assert params["group_by"] == ["publication_year"]
    assert "type:!editorial" in params["filter"][0]
    assert cache["A001"]["first_pub_year"] == 2010
    assert cache["A001"]["works_by_year"] == {"1980": 1, "2010": 2, "2014": 1}
    assert cache["A001"]["h_index"] == 8
    assert credits == 1
    assert saved[-1][0] == cache


def test_career_fetch_respects_credit_cap_and_refreshes_after_180_days():
    logger = FakeLogger()
    today = date(2026, 11, 28)
    stale = (today - timedelta(days=181)).isoformat()
    cache = {
        "A001": {"first_pub_year": 2000, "career_fetched_at": stale},
        "A002": {
            "first_pub_year": 2000,
            "career_fetched_at": (today - timedelta(days=20)).isoformat(),
        },
    }
    calls = []
    with pytest.raises(fetcher.Stop, match="max-credits"):
        fetcher.fetch_region_career_metrics(
            ["A001", "A003"],
            cache,
            config={},
            request_json=lambda url, *, logger: calls.append(url) or {},
            logger=logger,
            budget=FakeBudget(),
            max_credits=Decimal(0),
            fetched_at=today.isoformat(),
        )
    assert calls == []
    # The stale row is refreshed, while fresh career data is not requested.
    assert fetcher.fetch_region_career_metrics(
        ["A002"],
        cache,
        config={},
        request_json=lambda *_args, **_kwargs: pytest.fail("fresh row was requested"),
        fetched_at=today.isoformat(),
    ) == (cache, Decimal(0))


def test_career_only_fetch_creates_a_readable_v2_cache_row(tmp_path):
    logger = FakeLogger()

    def request(*_args, **_kwargs):
        logger.request_metrics.append({"credits": Decimal(1)})
        return {"group_by": [{"key": "2020", "count": 1}]}

    cache, _ = fetcher.fetch_region_career_metrics(
        ["A009"],
        {},
        config={},
        request_json=request,
        logger=logger,
        budget=FakeBudget(),
        fetched_at="2026-11-28",
    )
    path = tmp_path / "cache.json"
    fetcher.write_cache(path, cache, "2026-11-28", schema=fetcher.SCHEMA)
    saved = fetcher.read_cache(path)["A009"]
    assert saved["h_index"] is None
    assert saved["first_pub_year"] == 2020
    assert saved["career_fetched_at"] == "2026-11-28"


def _patch_career_cli(monkeypatch, requests):
    real_career_fetch = fetcher.fetch_region_career_metrics

    class FakeApiCostLogger(FakeLogger):
        def __init__(self, *_args, **_kwargs):
            super().__init__()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def request(url, *, logger):
        requests.append(url)
        logger.request_metrics.append({"credits": Decimal(1)})
        if "/authors?" in url:
            ids = parse_qs(urlsplit(url).query)["filter"][0].removeprefix("openalex:").split("|")
            return {
                "results": [
                    {
                        "id": f"https://openalex.org/{author_id}",
                        "summary_stats": {"h_index": 3},
                        "cited_by_count": 12,
                        "counts_by_year": [],
                    }
                    for author_id in ids
                ]
            }
        return {"group_by": [{"key": "2020", "count": 2}]}

    def fetch_series(*args, **kwargs):
        return author_metrics.fetch_author_metrics(*args, request_json=request, **kwargs)

    def fetch_career(*args, **kwargs):
        return real_career_fetch(*args, request_json=request, **kwargs)

    monkeypatch.setattr(
        fetcher, "region_author_map", lambda _regions, **_kwargs: {"norway": {"A001"}}
    )
    monkeypatch.setattr(fetcher, "load_openalex_key", lambda: None)
    monkeypatch.setattr(fetcher, "resolve_openalex_budget", lambda: FakeBudget())
    monkeypatch.setattr(
        fetcher, "daily_logged_usage", lambda *_args, **_kwargs: (Decimal(0), Decimal(0))
    )
    monkeypatch.setattr(fetcher, "load_query_config", lambda _path: {})
    monkeypatch.setattr(fetcher, "ApiCostLogger", FakeApiCostLogger)
    monkeypatch.setattr(fetcher, "fetch_author_metrics", fetch_series)
    monkeypatch.setattr(fetcher, "fetch_region_career_metrics", fetch_career)


def test_career_backfill_series_persists_and_second_run_makes_no_requests(tmp_path, monkeypatch):
    output = tmp_path / "region_author_metrics.json"
    requests = []
    _patch_career_cli(monkeypatch, requests)
    args = [
        "--output",
        str(output),
        "--usage-log",
        str(tmp_path / "usage.jsonl"),
        "--career",
        "--backfill-series",
    ]

    assert fetcher.main(args) == 0
    rows = fetcher.read_cache(output)
    assert rows["A001"]["counts_by_year"] == []
    assert rows["A001"]["first_pub_year"] == 2020
    assert len(requests) == 2

    assert fetcher.main(args) == 0
    assert len(requests) == 2


def test_career_backfill_series_shares_max_credits_with_career_requests(tmp_path, monkeypatch):
    output = tmp_path / "region_author_metrics.json"
    requests = []
    _patch_career_cli(monkeypatch, requests)

    assert (
        fetcher.main(
            [
                "--output",
                str(output),
                "--usage-log",
                str(tmp_path / "usage.jsonl"),
                "--career",
                "--backfill-series",
                "--max-credits",
                "1",
            ]
        )
        == 0
    )
    assert len(requests) == 1
    assert "/authors?" in requests[0]
