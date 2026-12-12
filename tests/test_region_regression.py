"""Regression guard tests for region data."""

from __future__ import annotations

import json
import urllib.error
from pathlib import Path

import pytest

from atlas.build.region_regression import DEFAULT_LIMITS, compare, summarize_region
from scripts import check_region_regression
from scripts.check_region_regression import main


def _summary(works=1000, authors=100, **metrics):
    return {"works": works, "authors": authors, **metrics}


@pytest.mark.parametrize(
    ("old", "new", "field"),
    [
        (_summary(works=1000), _summary(works=949), "works"),
        (_summary(works=1000), _summary(works=0), "works"),
        (_summary(authors=100), _summary(authors=74), "authors"),
        *[
            (_summary(authors=100, **{field: 50}), _summary(authors=100, **{field: 47}), field)
            for field in (
                "first_pub_year",
                "early_career",
                "h_index",
                "m_quotient",
                "cited_by_count",
            )
        ],
        (
            _summary(authors=100, citations_by_year=50),
            _summary(authors=100, citations_by_year=47),
            "citations_by_year",
        ),
        (
            _summary(authors=100, first_pub_year=1),
            _summary(authors=100, first_pub_year=0),
            "first_pub_year",
        ),
    ],
)
def test_compare_regression_rules(old, new, field):
    assert field in {finding["field"] for finding in compare(old, new, DEFAULT_LIMITS)}


@pytest.mark.parametrize(
    ("old", "new", "field"),
    [
        (_summary(works=1000), _summary(works=950), "works"),  # exactly 5%
        (_summary(works=1000), _summary(works=980), "works"),  # exactly 20
        (_summary(authors=100), _summary(authors=95), "authors"),
        (_summary(authors=100), _summary(authors=80), "authors"),
        (_summary(authors=100, h_index=50), _summary(authors=100, h_index=48), "h_index"),
        *[
            (_summary(authors=100, **{field: 50}), _summary(authors=100, **{field: 48}), field)
            for field in (
                "first_pub_year",
                "early_career",
                "h_index",
                "m_quotient",
                "cited_by_count",
                "citations_by_year",
            )
        ],
        (_summary(authors=19, h_index=10), _summary(authors=19, h_index=9), "h_index"),
        (_summary(works=0), _summary(works=0), "works"),
    ],
)
def test_compare_safe_sides_of_limits(old, new, field):
    assert field not in {finding["field"] for finding in compare(old, new)}


def test_new_region_with_zero_works_passes():
    assert compare(None, _summary(works=0)) == []


def test_summarize_uses_real_fields_and_optional_series():
    row = {
        field: 1
        for field in ("first_pub_year", "early_career", "h_index", "m_quotient", "cited_by_count")
    }
    summary = summarize_region(
        {"authors": [row, {"h_index": None}]},
        {"stats": {"works_total": 7}},
        [{"author": {"citations_by_year": [{"year": 2020}]}}],
    )
    assert summary == {
        "works": 7,
        "authors": 2,
        "first_pub_year": 1,
        "early_career": 1,
        "h_index": 1,
        "m_quotient": 1,
        "cited_by_count": 1,
        "citations_by_year": 1,
    }
    assert "citations_by_year" not in summarize_region({"authors": []}, None, None)


def _write_region(root: Path, slug: str, *, works=100, authors=None):
    folder = root / slug
    (folder / "authors").mkdir(parents=True)
    authors = (
        authors
        if authors is not None
        else [
            {
                "author_id": "a",
                "first_pub_year": 2000,
                "early_career": False,
                "h_index": 2,
                "m_quotient": 1,
                "cited_by_count": 5,
            }
        ]
    )
    (folder / "index.json").write_text(json.dumps({"authors": authors}), encoding="utf-8")
    (folder / "region.json").write_text(
        json.dumps({"stats": {"works_total": works}}), encoding="utf-8"
    )
    for i, author in enumerate(authors):
        (folder / "authors" / f"{i}.json").write_text(
            json.dumps(
                {
                    "author": {
                        **author,
                        "citations_by_year": []
                        if author.get("first_pub_year") is None
                        else [{"year": 2020}],
                    }
                }
            ),
            encoding="utf-8",
        )


def test_missing_candidate_slug_fails(tmp_path, capsys):
    before, after = tmp_path / "before", tmp_path / "after"
    _write_region(before, "x")
    after.mkdir()
    assert main(["--before", str(before), "--after", str(after), "--region", "x"]) == 1
    assert "x:missing_slug" in capsys.readouterr().out


@pytest.mark.parametrize(("loss_each", "fails"), [(5, False), (6, True)])
def test_corpus_loss_boundary(tmp_path, loss_each, fails):
    before, after = tmp_path / "before", tmp_path / "after"
    for slug, works in (("one", 500), ("two", 500)):
        _write_region(before, slug, works=works)
    _write_region(after, "one", works=500 - loss_each)
    _write_region(after, "two", works=500 - loss_each)
    result = main(
        ["--before", str(before), "--after", str(after), "--region", "one", "--region", "two"]
    )
    assert (result == 1) is fails


def test_allow_suppresses_named_finding(tmp_path, capsys):
    before, after = tmp_path / "before", tmp_path / "after"
    _write_region(before, "x", authors=[{"author_id": "a", "first_pub_year": 2000}])
    _write_region(after, "x", authors=[{"author_id": "a", "first_pub_year": None}])
    before_file = before / "x/authors/0.json"
    after_file = after / "x/authors/0.json"
    before_doc, after_doc = json.loads(before_file.read_text()), json.loads(after_file.read_text())
    before_doc["author"]["citations_by_year"] = after_doc["author"]["citations_by_year"] = [
        {"year": 2020}
    ]
    before_file.write_text(json.dumps(before_doc), encoding="utf-8")
    after_file.write_text(json.dumps(after_doc), encoding="utf-8")
    assert (
        main(
            [
                "--before",
                str(before),
                "--after",
                str(after),
                "--region",
                "x",
                "--allow",
                "x:first_pub_year",
            ]
        )
        == 0
    )
    assert "ALLOWED x:first_pub_year" in capsys.readouterr().out


def test_incident_all_metrics_null_exits_one(tmp_path):
    before, after = tmp_path / "before", tmp_path / "after"
    rows = [
        {
            "author_id": str(i),
            "first_pub_year": 2000,
            "early_career": False,
            "h_index": 2,
            "m_quotient": 1,
            "cited_by_count": 5,
        }
        for i in range(30)
    ]
    _write_region(before, "incident", authors=rows)
    _write_region(
        after,
        "incident",
        authors=[
            {
                "author_id": str(i),
                "first_pub_year": None,
                "early_career": None,
                "h_index": None,
                "m_quotient": None,
                "cited_by_count": None,
            }
            for i in range(30)
        ],
    )
    assert main(["--before", str(before), "--after", str(after), "--region", "incident"]) == 1


def test_https_reads_only_index_and_region_with_fake_opener(tmp_path):
    _write_region(tmp_path, "x")
    calls = []

    class Response:
        def __init__(self, data):
            self.data = data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return self.data

    payloads = {
        "https://example.test/x/index.json": (tmp_path / "x/index.json").read_bytes(),
        "https://example.test/x/region.json": (tmp_path / "x/region.json").read_bytes(),
    }

    def opener(request, timeout):
        calls.append((request.full_url, request.get_header("User-agent"), timeout))
        return Response(payloads[request.full_url])

    assert (
        main(
            ["--before", "https://example.test", "--after", str(tmp_path), "--region", "x"],
            opener=opener,
        )
        == 0
    )
    assert [call[0].rsplit("/", 1)[-1] for call in calls] == ["index.json", "region.json"]
    assert all(call[1] == "atlas-regression-check/1.0" and call[2] == 20 for call in calls)


def test_https_retries_once_and_404_is_missing():
    from scripts.check_region_regression import _read_url

    calls = 0

    def opener(request, timeout):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("temporary")
        raise urllib.error.HTTPError(request.full_url, 404, "missing", {}, None)

    assert _read_url("https://example.test/nope", opener) is None
    assert calls == 2


def test_committed_kenya_self_compare():
    site_data = Path(__file__).resolve().parents[1] / "site/data"
    if not (site_data / "kenya/index.json").is_file():
        pytest.skip("committed Kenya region data is absent")
    assert main(["--before", str(site_data), "--after", str(site_data), "--region", "kenya"]) == 0


def test_missing_author_files_skip_the_series_rule(tmp_path):
    import shutil

    before, after = tmp_path / "before", tmp_path / "after"
    _write_region(before, "x")
    _write_region(after, "x")
    shutil.rmtree(after / "x" / "authors")
    assert main(["--before", str(before), "--after", str(after), "--region", "x"]) == 0


def test_new_regions_do_not_hide_a_corpus_loss(tmp_path, capsys):
    before, after = tmp_path / "before", tmp_path / "after"
    _write_region(before, "one", works=1000)
    _write_region(after, "one", works=980)
    _write_region(after, "two", works=500)
    args = ["--before", str(before), "--after", str(after), "--region", "one", "--region", "two"]
    assert main(args) == 1
    assert "corpus_works" in capsys.readouterr().out


def test_full_check_without_any_baseline_cannot_pass(tmp_path):
    registry = tmp_path / "registry.yml"
    registry.write_text("regions:\n  - {slug: x, site_data_dir: site/data/x}\n", encoding="utf-8")
    (tmp_path / "before").mkdir()
    _write_region(tmp_path / "after", "x")
    args = ["--before", str(tmp_path / "before"), "--after", str(tmp_path / "after")]
    assert main([*args, "--registry", str(registry)]) == 2


def test_save_baseline_cli_copies_pages_metadata_and_regression_is_detected(tmp_path, monkeypatch):
    monkeypatch.setattr(check_region_regression, "ROOT", tmp_path)
    registry = tmp_path / "regions/_registry.yml"
    registry.parent.mkdir()
    registry.write_text(
        "schema_version: 1\nregions:\n  - {slug: x, name: X, tier: A, parent: null, "
        "status: active, site_data_dir: site/data/x, predicate: {}}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("atlas.regions.hosting.hosting_tier", lambda slug, size: "pages")
    after = tmp_path / "site/data"
    _write_region(after, "x", works=1000)
    baseline = tmp_path / "saved"
    assert main(["--after", str(after), "--save-baseline", str(baseline)]) == 0
    for name in ("index.json", "region.json"):
        assert (baseline / "x" / name).read_bytes() == (after / "x" / name).read_bytes()
    (after / "x/region.json").write_text(
        json.dumps({"stats": {"works_total": 0}}), encoding="utf-8"
    )
    assert main(["--before", str(baseline), "--after", str(after), "--region", "x"]) == 1


def test_save_baseline_refuses_to_replace_outside_interim(tmp_path, monkeypatch):
    monkeypatch.setattr(check_region_regression, "ROOT", tmp_path)
    registry = tmp_path / "regions/_registry.yml"
    registry.parent.mkdir()
    registry.write_text(
        "schema_version: 1\nregions:\n  - {slug: x, name: X, tier: A, parent: null, "
        "status: active, site_data_dir: site/data/x, predicate: {}}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("atlas.regions.hosting.hosting_tier", lambda slug, size: "pages")
    destination = tmp_path / "existing"
    destination.mkdir()
    assert main(["--save-baseline", str(destination)]) == 2
    assert destination.is_dir()


def test_require_baseline_finds_missing_selected_region(tmp_path, capsys):
    after = tmp_path / "after"
    _write_region(after, "x")
    before = tmp_path / "before"
    before.mkdir()
    assert (
        main(
            ["--before", str(before), "--after", str(after), "--region", "x", "--require-baseline"]
        )
        == 1
    )
    assert "x:missing_baseline" in capsys.readouterr().out


def test_new_authors_without_career_data_are_not_a_loss() -> None:
    before = {"works": 100, "authors": 47, "h_index": 46}
    assert compare(before, {"works": 120, "authors": 55, "h_index": 46}) == []
    assert compare(before, {"works": 99, "authors": 44, "h_index": 43}) == []
    lost = compare(before, {"works": 120, "authors": 55, "h_index": 40})
    assert [finding["field"] for finding in lost] == ["h_index"]
