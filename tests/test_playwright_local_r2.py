"""Unit tests for local Playwright fulfilment of R2-hosted data."""

from __future__ import annotations

from pathlib import Path

from scripts._playwright_local_r2 import fulfill_local_r2, install_local_r2_routes


class Request:
    def __init__(self, url: str):
        self.url = url


class Route:
    def __init__(self):
        self.response = None
        self.continued = False

    def fulfill(self, **kwargs):
        self.response = kwargs

    def continue_(self):
        self.continued = True


def test_region_url_maps_under_assembled_data_and_sets_content_type(tmp_path: Path):
    assembled = tmp_path / "site"
    payload = assembled / "data" / "sample-country" / "authors" / "A123.json"
    payload.parent.mkdir(parents=True)
    payload.write_text('{"author":"Ada"}', encoding="utf-8")
    route = Route()

    handled = fulfill_local_r2(
        route,
        Request("https://data.plastiverse.live/regions/sample-country/authors/A123.json"),
        assembled,
    )

    assert handled
    assert route.response == {
        "status": 200,
        "body": b'{"author":"Ada"}',
        "content_type": "application/json",
        "headers": {"Access-Control-Allow-Origin": "*"},
    }


def test_region_path_traversal_is_rejected_as_missing(tmp_path: Path):
    assembled = tmp_path / "site"
    outside = tmp_path / "outside.json"
    outside.write_text("private", encoding="utf-8")
    route = Route()

    handled = fulfill_local_r2(
        route,
        Request("https://data.plastiverse.live/regions/sample-country/%2e%2e/../outside.json"),
        assembled,
    )

    assert handled
    assert route.response["status"] == 404
    assert route.response["content_type"] == "text/plain"


def test_missing_region_file_returns_404(tmp_path: Path):
    route = Route()

    handled = fulfill_local_r2(
        route,
        Request("https://data.plastiverse.live/regions/sample-country/missing.parquet"),
        tmp_path / "site",
    )

    assert handled
    assert route.response["status"] == 404
    assert route.response["headers"] == {"Access-Control-Allow-Origin": "*"}


def test_local_gx3_file_maps_from_author_shards(tmp_path: Path):
    shards = tmp_path / "author_shards"
    payload = shards / "authors" / "aa" / "aab.json"
    payload.parent.mkdir(parents=True)
    payload.write_text("{}", encoding="utf-8")
    route = Route()

    handled = fulfill_local_r2(
        route,
        Request("https://data.plastiverse.live/gx3/authors/aa/aab.json"),
        tmp_path / "site",
        shards,
    )

    assert handled
    assert route.response["status"] == 200
    assert route.response["content_type"] == "application/json"


def test_absent_local_gx3_file_passes_through(tmp_path: Path):
    route = Route()

    handled = fulfill_local_r2(
        route,
        Request("https://data.plastiverse.live/gx3/manifest.json"),
        tmp_path / "site",
        tmp_path / "missing-shards",
    )

    assert not handled


def test_install_registers_region_and_gx3_routes():
    class Context:
        routes = []

        def route(self, pattern, handler):
            self.routes.append((pattern, handler))

    context = Context()
    install_local_r2_routes(context, Path("site"), Path("shards"))

    assert [pattern for pattern, _ in context.routes] == [
        "https://data.plastiverse.live/regions/**",
        "https://data.plastiverse.live/gx3/**",
    ]
