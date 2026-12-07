"""Offline tests for the weekly alert feed (ALERTS-GLOBAL slice 1). No network: HTTP is faked."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from atlas.alerts import feed
from atlas.ingest.openalex import OpenAlexRateLimitError
from atlas.regions.registry import regions

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "alerts"
WEEK_FIXTURES = FIXTURES / "week"
INSTITUTION_REGIONS = FIXTURES / "institution_regions.json"
SCRIPT = ROOT / "scripts" / "fetch_alert_week.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("fetch_alert_week", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


script = _load_script()


@pytest.fixture(scope="module")
def taxonomy():
    return script._load_yaml(ROOT / "config" / "taxonomy.yml")


@pytest.fixture(scope="module")
def rules():
    return feed.place_rules(regions())


@pytest.fixture(scope="module")
def institution_regions():
    return script.load_institution_regions(INSTITUTION_REGIONS)


def _work(work_id: str, **fields) -> dict:
    base = {
        "id": f"https://openalex.org/{work_id}",
        "doi": None,
        "title": "Plain title",
        "publication_date": "2026-11-24",
        "abstract_inverted_index": None,
        "topics": [],
        "authorships": [],
        "primary_location": None,
    }
    base.update(fields)
    return base


def _index(text: str) -> dict[str, list[int]]:
    index: dict[str, list[int]] = {}
    for position, word in enumerate(text.split(" ")):
        index.setdefault(word, []).append(position)
    return index


def _normalise(work, taxonomy, rules, institution_regions=None):
    return feed.normalize_work(
        work, taxonomy=taxonomy, rules=rules, institution_regions=institution_regions or {}
    )


# ---------------------------------------------------------------------------
# Week bounds
# ---------------------------------------------------------------------------


def test_week_bounds_cover_monday_to_sunday():
    assert feed.week_bounds(date(2026, 11, 23)) == (date(2026, 11, 23), date(2026, 11, 29))
    assert feed.week_bounds(date(2026, 11, 29)) == (date(2026, 11, 23), date(2026, 11, 29))
    assert feed.week_bounds(date(2026, 11, 25)) == (date(2026, 11, 23), date(2026, 11, 29))


def test_previous_week_bounds_from_a_monday_and_a_sunday():
    assert feed.previous_week_bounds(date(2026, 11, 30)) == (
        date(2026, 11, 23),
        date(2026, 11, 29),
    )
    assert feed.previous_week_bounds(date(2026, 11, 29)) == (
        date(2026, 11, 16),
        date(2026, 11, 22),
    )


def test_request_uses_week_publication_dates_and_active_query():
    config = script.load_query_config(script.CONFIG_PATH)
    url = script.build_global_url(
        config,
        start_date="2026-11-23",
        end_date="2026-11-29",
        cursor="*",
        per_page=feed.PAGE_SIZE,
    )
    assert "from_publication_date%3A2026-11-23" in url or "from_publication_date:2026-11-23" in url
    assert "to_publication_date%3A2026-11-29" in url or "to_publication_date:2026-11-29" in url
    assert "per-page=100" in url


# ---------------------------------------------------------------------------
# Topics, places and privacy
# ---------------------------------------------------------------------------


def test_work_with_two_topics_gets_both_topic_ids(taxonomy, rules):
    work = _work(
        "W1",
        title="Microplastic abundance at the beach",
        abstract_inverted_index=_index(
            "Microplastic abundance was measured on the beach near a wastewater treatment plant"
        ),
    )
    record = _normalise(work, taxonomy, rules)
    assert "occurrence_and_monitoring" in record["topic_ids"]
    assert "wastewater_and_treatment" in record["topic_ids"]
    assert record["topic_ids"] == sorted(set(record["topic_ids"]))


def test_multi_country_work_lists_each_country_once(taxonomy, rules):
    work = _work(
        "W1",
        authorships=[
            {
                "author": {"id": "https://openalex.org/A1"},
                "institutions": [{"id": "https://openalex.org/I1", "country_code": "US"}],
            },
            {
                "author": {"id": "https://openalex.org/A2"},
                "institutions": [{"id": "https://openalex.org/I2", "country_code": "de"}],
            },
            {
                "author": {"id": "https://openalex.org/A3"},
                "institutions": [{"id": "https://openalex.org/I3", "country_code": "US"}],
            },
        ],
    )
    record = _normalise(work, taxonomy, rules)
    assert record["country_codes"] == ["DE", "US"]
    assert record["author_ids"] == ["A1", "A2", "A3"]
    assert record["author_names"] == []
    assert record["institution_ids"] == ["I1", "I2", "I3"]


def test_author_display_names_are_ordered_bounded_and_email_cleaned(taxonomy, rules):
    work = _work(
        "W1",
        authorships=[
            {"author": {"display_name": "  Ada  Lovelace ", "id": "A1"}},
            {"author": {"display_name": "Grace Hopper <grace@example.org>", "id": "A2"}},
            {"author": {"display_name": "X" * 120, "id": "A3"}},
            {"author": {"display_name": "", "id": "A4"}},
        ],
    )
    record = _normalise(work, taxonomy, rules)
    assert record["author_names"] == ["Ada Lovelace", "Grace Hopper", "X" * 100]
    assert "@" not in json.dumps(record)


def test_california_work_gets_registry_region_id(taxonomy, rules, institution_regions):
    work = _work(
        "W1",
        authorships=[
            {
                "author": {"id": "https://openalex.org/A1"},
                "institutions": [{"id": "https://openalex.org/I1", "country_code": "US"}],
            }
        ],
    )
    record = _normalise(work, taxonomy, rules, institution_regions)
    assert "california" in record["region_ids"]
    assert record["country_codes"] == ["US"]


def test_same_country_outside_the_region_is_not_california(taxonomy, rules, institution_regions):
    work = _work(
        "W2",
        authorships=[
            {
                "author": {"id": "https://openalex.org/A3"},
                "institutions": [{"id": "https://openalex.org/I3", "country_code": "US"}],
            }
        ],
    )
    record = _normalise(work, taxonomy, rules, institution_regions)
    assert "california" not in record["region_ids"]
    assert record["country_codes"] == ["US"]


def test_country_only_region_matches_by_country(taxonomy):
    from atlas.regions.registry import Predicate, Region

    country_region = Region(
        slug="testland",
        name="Testland",
        tier="A",
        parent=None,
        status="active",
        predicate=Predicate(country_codes=("NO",)),
    )
    retired = Region(
        slug="oldland",
        name="Oldland",
        tier="A",
        parent=None,
        status="retired",
        predicate=Predicate(country_codes=("NO",)),
    )
    rules = feed.place_rules([country_region, retired])
    work = _work(
        "W3",
        authorships=[
            {
                "author": {"id": "https://openalex.org/A9"},
                "institutions": [{"id": "https://openalex.org/I9", "country_code": "NO"}],
            }
        ],
    )
    record = _normalise(work, taxonomy, rules)
    assert record["region_ids"] == ["testland"]


def test_zero_work_country_is_absent_from_the_payload(taxonomy, rules):
    works = [
        _normalise(
            _work(
                "W1",
                authorships=[
                    {
                        "author": {"id": "https://openalex.org/A1"},
                        "institutions": [{"id": "https://openalex.org/I1", "country_code": "US"}],
                    }
                ],
            ),
            taxonomy,
            rules,
        )
    ]
    payload = feed.build_payload(
        week_start=date(2026, 11, 23),
        week_end=date(2026, 11, 29),
        query_version="v",
        query_hash="h",
        taxonomy_version="t",
        status="complete",
        works=works,
        sources=[],
        sources_missing=[],
        generated_at="2026-11-30T00:00:00Z",
    )
    assert all("NO" not in work["country_codes"] for work in payload["works"])
    assert "norway" not in {slug for work in payload["works"] for slug in work["region_ids"]}


def test_raw_affiliation_strings_never_reach_the_record(taxonomy, rules):
    work = _work(
        "W1",
        authorships=[
            {
                "author": {"id": "https://openalex.org/A1"},
                "raw_affiliation_strings": ["Secret Lab, California"],
                "institutions": [{"id": "https://openalex.org/I1", "country_code": "US"}],
            }
        ],
    )
    record = _normalise(work, taxonomy, rules)
    assert "Secret Lab" not in json.dumps(record)
    assert set(record) == {
        "id",
        "title",
        "publication_date",
        "topic_ids",
        "country_codes",
        "region_ids",
        "author_ids",
        "author_names",
        "institution_ids",
        "source_id",
        "source_type",
        "url",
        "abstract_excerpt",
        "abstract_state",
    }


def test_url_prefers_doi_then_landing_page(taxonomy, rules):
    with_doi = _normalise(
        _work(
            "W1",
            doi="https://doi.org/10.1/x",
            primary_location={"landing_page_url": "https://e.org/x", "source": None},
        ),
        taxonomy,
        rules,
    )
    landing = _normalise(
        _work("W2", primary_location={"landing_page_url": "https://e.org/y", "source": None}),
        taxonomy,
        rules,
    )
    neither = _normalise(_work("W3"), taxonomy, rules)
    assert with_doi["url"] == "https://doi.org/10.1/x"
    assert landing["url"] == "https://e.org/y"
    assert neither["url"] is None


# ---------------------------------------------------------------------------
# Abstracts
# ---------------------------------------------------------------------------


def test_excerpt_is_capped_at_eighty_words():
    text = " ".join(f"w{i}" for i in range(100))
    excerpt, state = feed.abstract_excerpt(_index(text))
    assert excerpt is not None
    assert len(excerpt.split(" ")) == 80
    assert excerpt == " ".join(f"w{i}" for i in range(80))
    assert state == "truncated"


def test_short_abstract_is_complete_and_whitespace_normalised():
    index = {"Plastics": [0], "in": [1], "rivers": [2]}
    assert feed.abstract_excerpt(index) == ("Plastics in rivers", "complete")


def test_byte_cap_with_multibyte_text_ends_at_a_word_boundary():
    word = "ü" * 30  # 60 bytes per word
    index = _index(" ".join([word] * 25))
    excerpt, state = feed.abstract_excerpt(index)
    assert excerpt is not None
    assert len(excerpt.encode("utf-8")) <= feed.EXCERPT_MAX_BYTES
    assert excerpt.split(" ") == [word] * 19
    assert state == "truncated"
    excerpt.encode("utf-8").decode("utf-8")


def test_single_giant_token_is_cut_at_a_character_boundary():
    giant = "é" * 1000  # 2 bytes per character
    excerpt, state = feed.abstract_excerpt(_index(giant))
    assert excerpt is not None
    assert len(excerpt.encode("utf-8")) <= feed.EXCERPT_MAX_BYTES
    assert excerpt == "é" * 600
    assert state == "truncated"


def test_combining_marks_are_not_split_from_their_base():
    token = "é" * 700  # 3 bytes per grapheme cluster
    excerpt, state = feed.abstract_excerpt(_index(token))
    assert excerpt is not None
    assert len(excerpt.encode("utf-8")) <= feed.EXCERPT_MAX_BYTES
    assert excerpt == "é" * 400
    assert state == "truncated"


@pytest.mark.parametrize("index", [None, {}, "not a mapping", {"": []}])
def test_missing_index_is_unavailable_and_keeps_the_work(index, taxonomy, rules):
    assert feed.abstract_excerpt(index) == (None, "unavailable")
    record = _normalise(_work("W1", abstract_inverted_index=index), taxonomy, rules)
    assert record["abstract_excerpt"] is None
    assert record["abstract_state"] == "unavailable"
    assert record["id"] == "W1"


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------


def test_null_metrics_and_failed_batch_are_recorded_as_missing():
    ids = [f"S{n}" for n in range(1, 151)]
    calls: list[str] = []

    def call(url: str) -> dict:
        calls.append(url)
        if len(calls) == 1:
            raise RuntimeError("batch failed")
        return {
            "results": [
                {
                    "id": "https://openalex.org/S149",
                    "display_name": "Journal B",
                    "issn_l": None,
                    "type": "journal",
                    "summary_stats": {"2yr_mean_citedness": None, "h_index": None},
                },
            ]
        }

    sources, missing = feed.fetch_source_metrics(ids, call)
    assert len(calls) == 2
    ordered = sorted(ids)
    assert missing == sorted(ordered[:100] + [sid for sid in ordered[100:] if sid != "S149"])
    assert len(sources) == 150
    failed = next(source for source in sources if source["id"] == "S1")
    assert failed["display_name"] is None and failed["two_yr_mean_citedness"] is None
    null_stats = next(source for source in sources if source["id"] == "S149")
    assert null_stats["display_name"] == "Journal B"
    assert null_stats["two_yr_mean_citedness"] is None
    assert null_stats["h_index"] is None


def test_source_metrics_are_read_from_summary_stats():
    body = {
        "results": [
            {
                "id": "https://openalex.org/S7",
                "display_name": "J",
                "issn_l": "1111-2222",
                "type": "journal",
                "summary_stats": {"2yr_mean_citedness": 2.34567, "h_index": 12},
            }
        ]
    }
    sources, missing = feed.fetch_source_metrics(["S7"], lambda url: body)
    assert missing == []
    assert sources == [
        {
            "id": "S7",
            "display_name": "J",
            "type": "journal",
            "issn_l": "1111-2222",
            "two_yr_mean_citedness": 2.346,
            "h_index": 12,
        }
    ]


def test_source_url_matches_the_metrics_fetcher_pattern():
    url = feed.sources_url(["S1", "S2"])
    assert url.startswith("https://api.openalex.org/sources?")
    assert "per-page=100" in url


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------


_PAGE_COUNTER = iter(range(1, 10_000))


def _page(next_cursor) -> dict:
    return {
        "meta": {"next_cursor": next_cursor},
        "results": [_work(f"W{next(_PAGE_COUNTER)}")],
    }


def test_run_complete_when_cursor_ends():
    source = script.FixtureOpenAlex([_page("c2"), _page(None)], feed.PageBudget(10))
    works, status = feed.collect_works(source)
    assert status == "complete"
    assert len(works) == 2


def test_run_empty_is_an_explicit_zero_work_file():
    works, status = feed.collect_works(
        script.FixtureOpenAlex(
            [{"meta": {"next_cursor": None}, "results": []}], feed.PageBudget(10)
        )
    )
    payload = feed.build_payload(
        week_start=date(2026, 11, 23),
        week_end=date(2026, 11, 29),
        query_version="v",
        query_hash="h",
        taxonomy_version="t",
        status=status,
        works=works,
        sources=[],
        sources_missing=[],
        generated_at="x",
    )
    assert works == []
    assert payload["status"] == "empty"
    assert payload["count"] == 0
    assert payload["works"] == []


def test_run_exhausted_when_max_pages_hit_with_a_next_cursor():
    source = script.FixtureOpenAlex([_page("c2"), _page("c3"), _page(None)], feed.PageBudget(2))
    works, status = feed.collect_works(source)
    assert status == "exhausted"
    assert len(works) == 2


def test_run_partial_when_an_error_happens_mid_run():
    source = script.FixtureOpenAlex(
        [_page("c2"), {"error": "HTTP 500"}, _page(None)], feed.PageBudget(10)
    )
    works, status = feed.collect_works(source)
    assert status == "partial"
    assert len(works) == 1


def test_run_partial_when_fixture_pages_end_before_the_cursor():
    works, status = feed.collect_works(script.FixtureOpenAlex([_page("c2")], feed.PageBudget(10)))
    assert status == "partial"
    assert len(works) == 1


class _FakeLogger:
    def __init__(self) -> None:
        self._metrics: list[dict] = []

    @property
    def request_metrics(self) -> tuple[dict, ...]:
        return tuple(dict(record) for record in self._metrics)


def _live_client(responses, *, page_budget, budget=None):
    logger = _FakeLogger()
    urls: list[str] = []

    def request(url, *, logger, attempts=1, timeout=60):
        urls.append(url)
        outcome = responses.pop(0)
        if isinstance(outcome, Exception):
            logger._metrics.append(
                {
                    "credits": 0,
                    "credits_known": False,
                    "cost_usd": None,
                    "cost_known": False,
                    "status_code": 429,
                }
            )
            raise outcome
        logger._metrics.append(
            {
                "credits": 10,
                "credits_known": True,
                "cost_usd": "0.001",
                "cost_known": True,
                "status_code": 200,
            }
        )
        return outcome

    budget = budget or SimpleNamespace(
        reserve_error=lambda **kwargs: None,
        max_credits=None,
        max_cost_usd=None,
        cost_per_credit_usd=Decimal("0.0001"),
    )
    client = script.LiveOpenAlex(
        config=script.load_query_config(script.CONFIG_PATH),
        week_start=date(2026, 11, 23),
        week_end=date(2026, 11, 29),
        budget=budget,
        logger=logger,
        prior_cost=Decimal(0),
        prior_credits=Decimal(0),
        page_budget=page_budget,
        request=request,
        sleep=lambda seconds: None,
    )
    return client, urls


def test_live_run_stops_at_max_pages_and_counts_retries_against_the_cap():
    responses = [OpenAlexRateLimitError("slow down"), _page("c2")]
    client, urls = _live_client(responses, page_budget=feed.PageBudget(1))
    works, status = feed.collect_works(client)
    assert status == "exhausted"
    assert works == []
    assert len(urls) == 1


def test_live_run_retries_a_rate_limit_within_the_cap():
    responses = [OpenAlexRateLimitError("slow down"), _page(None)]
    client, urls = _live_client(responses, page_budget=feed.PageBudget(3))
    works, status = feed.collect_works(client)
    assert status == "complete"
    assert len(works) == 1
    assert len(urls) == 2
    assert all("from_publication_date" in url for url in urls)


def test_live_run_stops_as_exhausted_on_budget():
    budget = SimpleNamespace(
        reserve_error=lambda **kwargs: "OpenAlex cost limit lacks reserve",
        max_credits=None,
        max_cost_usd=None,
        cost_per_credit_usd=Decimal("0.0001"),
    )
    client, urls = _live_client([], page_budget=feed.PageBudget(10), budget=budget)
    works, status = feed.collect_works(client)
    assert status == "exhausted"
    assert urls == []


def test_live_run_with_unexpected_pricing_is_partial():
    client, _ = _live_client([_page(None)], page_budget=feed.PageBudget(10))
    client.logger._metrics.clear()

    def expensive(url, *, logger, attempts=1, timeout=60):
        logger._metrics.append(
            {
                "credits": 25,
                "credits_known": True,
                "cost_usd": "0.0025",
                "cost_known": True,
                "status_code": 200,
            }
        )
        return _page(None)

    client.request = expensive
    works, status = feed.collect_works(client)
    assert status == "partial"
    assert works == []


def test_checksum_covers_content_but_not_generated_at():
    kwargs = dict(
        week_start=date(2026, 11, 23),
        week_end=date(2026, 11, 29),
        query_version="v",
        query_hash="h",
        taxonomy_version="t",
        status="complete",
        works=[_work("W1")],
        sources=[],
        sources_missing=[],
    )
    first = feed.build_payload(generated_at="2026-11-30T01:00:00Z", **kwargs)
    second = feed.build_payload(generated_at="2026-12-01T01:00:00Z", **kwargs)
    assert first["checksum"] == second["checksum"]
    changed = feed.build_payload(
        **{**kwargs, "works": [_work("W1", title="Other")]}, generated_at="x"
    )
    assert changed["checksum"] != first["checksum"]


# ---------------------------------------------------------------------------
# Fixture run
# ---------------------------------------------------------------------------


def _run_fixture(out: Path) -> bytes:
    code = script.main(
        [
            "--fixtures",
            str(WEEK_FIXTURES),
            "--week",
            "2026-11-25",
            "--max-pages",
            "10",
            "--institution-regions",
            str(INSTITUTION_REGIONS),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    return out.read_bytes()


def test_fixture_run_builds_the_week_and_reruns_byte_identically(tmp_path):
    first = _run_fixture(tmp_path / "first.json")
    second = _run_fixture(tmp_path / "second.json")
    assert first == second

    payload = json.loads(first)
    assert payload["schema_version"] == "alerts-week-v1"
    assert payload["week_start"] == "2026-11-23"
    assert payload["week_end"] == "2026-11-29"
    assert payload["status"] == "complete"
    assert payload["count"] == 3
    assert [work["id"] for work in payload["works"]] == [
        "W1000000001",
        "W1000000002",
        "W1000000003",
    ]
    # Since stage 4 every country is a registry region, so a California + German work also
    # carries the country-wide regions of its affiliation countries.
    assert payload["works"][0]["region_ids"] == ["california", "germany", "united-states"]
    assert payload["works"][0]["abstract_state"] == "complete"
    assert payload["works"][1]["abstract_state"] == "unavailable"
    assert payload["sources_missing"] == ["S2"]
    assert payload["sources"][0]["two_yr_mean_citedness"] == 3.5
    assert payload["sources"][1]["two_yr_mean_citedness"] is None
    assert "Texas State Lab" not in first.decode("utf-8")
    assert "raw_affiliation" not in first.decode("utf-8")


def test_fixture_run_with_a_failed_source_batch_keeps_the_works(tmp_path):
    fixtures = tmp_path / "week"
    (fixtures / "pages").mkdir(parents=True)
    (fixtures / "sources").mkdir()
    for page in (WEEK_FIXTURES / "pages").glob("*.json"):
        (fixtures / "pages" / page.name).write_bytes(page.read_bytes())
    (fixtures / "sources" / "batch_001.json").write_text('{"error": "HTTP 503"}', encoding="utf-8")

    out = tmp_path / "out.json"
    script.main(["--fixtures", str(fixtures), "--week", "2026-11-23", "--out", str(out)])
    payload = json.loads(out.read_bytes())
    assert payload["count"] == 3
    assert payload["sources_missing"] == ["S1", "S2"]
    assert all(source["two_yr_mean_citedness"] is None for source in payload["sources"])


def test_fixture_run_without_pages_is_partial_not_empty(tmp_path):
    out = tmp_path / "none.json"
    script.main(
        ["--fixtures", str(tmp_path / "missing"), "--week", "2026-11-23", "--out", str(out)]
    )
    payload = json.loads(out.read_bytes())
    assert payload["status"] == "partial"
    assert payload["count"] == 0
    assert payload["works"] == []
    assert payload["sources_missing"] == []


def test_planned_region_is_tagged(taxonomy):
    from atlas.regions.registry import Predicate, Region

    planned = Region(
        slug="kenya",
        name="Kenya",
        tier="C",
        parent=None,
        status="planned",
        predicate=Predicate(country_codes=("KE",)),
    )
    work = _work(
        "W4",
        authorships=[
            {
                "author": {"id": "https://openalex.org/A4"},
                "institutions": [{"id": "https://openalex.org/I4", "country_code": "KE"}],
            }
        ],
    )
    record = _normalise(work, taxonomy, feed.place_rules([planned]))
    assert record["region_ids"] == ["kenya"]


def test_institution_map_reads_the_registry_parquet(tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    path = tmp_path / "institutions.parquet"
    pq.write_table(
        pa.table(
            {
                "openalex_id": ["https://openalex.org/I1", None],
                "region": ["California", "Oslo"],
                "country_code": ["US", "NO"],
                "extra": [1, 2],
            }
        ),
        path,
    )
    assert script.load_institution_regions(path) == {
        "I1": {"region": "California", "country_code": "US"}
    }
    assert (
        script.load_institution_regions(None)
        == script.load_institution_regions(script.DEFAULT_INSTITUTION_REGISTRY)
        or not script.DEFAULT_INSTITUTION_REGISTRY.is_file()
    )
