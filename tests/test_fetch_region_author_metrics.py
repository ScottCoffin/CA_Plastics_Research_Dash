from __future__ import annotations

import json
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest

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
    assert cache["A000"] == {"h_index": 7, "cited_by_count": 40, "fetched_at": "2026-11-28"}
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
                    "A001": {"h_index": 5, "cited_by_count": 12, "fetched_at": "2026-11-28"},
                    "bad": {"h_index": 2, "cited_by_count": 3, "fetched_at": "2026-11-28"},
                    "A002": {"h_index": 2, "cited_by_count": 3, "fetched_at": "no-date"},
                },
            }
        ),
        encoding="utf-8",
    )
    rows = fetcher.read_cache(path)
    assert list(rows) == ["A001"]
    fetcher.write_cache(path, rows, "2026-11-28")
    assert fetcher.read_cache(path) == rows
