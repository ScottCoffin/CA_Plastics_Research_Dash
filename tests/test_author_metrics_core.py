from __future__ import annotations

from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest

from atlas.ingest import author_metrics as core


class Logger:
    def __init__(self):
        self.request_metrics = []


class Budget:
    cost_per_credit_usd = Decimal("0.0001")

    def __init__(self, error=None):
        self.error = error

    def reserve_error(self, **_kwargs):
        return self.error


def _ids(count):
    return [f"A{i:03}" for i in range(count)]


def _request(urls, logger):
    def call(url, *, logger):
        urls.append(url)
        ids = parse_qs(urlsplit(url).query)["filter"][0].removeprefix("openalex:").split("|")
        logger.request_metrics.append({"credits": 1})
        return {
            "results": [
                {
                    "id": f"https://openalex.org/{a}",
                    "summary_stats": {"h_index": 4},
                    "cited_by_count": 10,
                }
                for a in ids
            ]
        }

    return call


def test_batches_and_injects_request_function():
    urls = []
    logger = Logger()
    rows, credits = core.fetch_author_metrics(
        _ids(205),
        {},
        request_json=_request(urls, logger),
        logger=logger,
        budget=Budget(),
        fetched_at="2026-11-28",
    )
    assert len(urls) == 3
    assert [len(parse_qs(urlsplit(u).query)["filter"][0].split("|")) for u in urls] == [100, 100, 5]
    assert len(rows) == 205 and rows["A000"]["h_index"] == 4
    assert credits == Decimal(3)


def test_fresh_and_offline_rows_do_not_request():
    cache = {"A001": {"h_index": 2, "cited_by_count": 3, "fetched_at": "2026-11-01"}}

    def call(*_args, **_kwargs):
        pytest.fail("request should not run")

    rows, credits = core.fetch_author_metrics(
        ["A001"],
        cache,
        request_json=call,
        logger=Logger(),
        budget=Budget(),
        fetched_at="2026-11-28",
    )
    assert rows == cache and credits == 0
    rows, credits = core.fetch_author_metrics(["A002"], cache, offline=True, request_json=call)
    assert rows == cache and credits == 0


def test_force_refetches_fresh_rows_for_series_backfill():
    # --backfill-series: fresh rows lacking counts_by_year are refetched (lead fix 2026-12-10).
    cache = {
        "A001": {"h_index": 2, "cited_by_count": 3, "fetched_at": "2026-11-27"},
        "A002": {"h_index": 1, "cited_by_count": 1, "fetched_at": "2026-11-27"},
    }
    urls, logger = [], Logger()
    rows, credits = core.fetch_author_metrics(
        ["A001", "A002"],
        cache,
        request_json=_request(urls, logger),
        logger=logger,
        budget=Budget(),
        fetched_at="2026-11-28",
        force=["A001"],
    )
    assert len(urls) == 1
    assert parse_qs(urlsplit(urls[0]).query)["filter"][0].removeprefix("openalex:") == "A001"
    assert rows["A001"]["h_index"] == 4 and rows["A002"]["h_index"] == 1
    assert credits == Decimal(1)


def test_credit_and_budget_guards_stop_before_extra_request():
    urls, logger = [], Logger()
    with pytest.raises(core.Stop, match="max-credits"):
        core.fetch_author_metrics(
            _ids(205),
            {},
            request_json=_request(urls, logger),
            logger=logger,
            budget=Budget(),
            max_credits=Decimal(1),
            fetched_at="2026-11-28",
        )
    assert len(urls) == 1
    with pytest.raises(core.Stop, match="budget"):
        core.fetch_author_metrics(
            ["A001"],
            {},
            request_json=_request(urls, logger),
            logger=logger,
            budget=Budget("budget closed"),
        )


def test_cache_reads_legacy_and_writes_shared_schema(tmp_path):
    path = tmp_path / "cache.json"
    core.write_cache(
        path,
        {"A001": {"h_index": 1, "cited_by_count": 2, "fetched_at": "2026-11-28"}},
        "2026-11-28",
        schema=core.LEGACY_SCHEMA,
    )
    assert core.read_cache(path)["A001"]["h_index"] == 1
    core.write_cache(path, core.read_cache(path), "2026-11-28", schema=core.SCHEMA)
    assert core.read_cache(path)["A001"]["cited_by_count"] == 2
