from __future__ import annotations

import json

import pytest

from atlas.ingest import orcid, wikidata_photos
from scripts import fetch_global_author_enrichment as enrichment


def _authors(count):
    return [
        {
            "author_id": f"A{i}",
            "orcid": f"0000-0000-0000-{i:04d}",
            "name": f"Person{i} Example",
        }
        for i in range(count)
    ]


def _sparql_binding(
    orcid, name, image="https://commons.wikimedia.org/wiki/Special:FilePath/Portrait.jpg"
):
    return {
        "orcid": {"value": f"https://orcid.org/{orcid}"},
        "item": {"value": "http://www.wikidata.org/entity/Q1"},
        "itemLabel": {"value": name},
        "image": {"value": image},
    }


def _commons_payload():
    return {
        "query": {
            "pages": {
                "1": {
                    "title": "File:Portrait.jpg",
                    "imageinfo": [
                        {
                            "thumburl": "https://upload.wikimedia.org/thumb.jpg",
                            "descriptionurl": "https://commons.wikimedia.org/wiki/File:Portrait.jpg",
                            "extmetadata": {
                                "LicenseShortName": {"value": "CC BY 4.0"},
                                "Artist": {"value": "Jane Doe"},
                                "Credit": {"value": "Jane Doe"},
                            },
                        }
                    ],
                }
            }
        }
    }


def test_wikidata_batches_450_authors_into_three_sparql_requests(tmp_path, monkeypatch):
    monkeypatch.setattr(enrichment, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(enrichment, "OUT", tmp_path / "cache/authors.json")
    calls = []

    def sparql(query):
        calls.append(query)
        return {"results": {"bindings": []}}

    monkeypatch.setattr(wikidata_photos, "sparql_request", sparql)
    monkeypatch.setattr(
        wikidata_photos, "commons_request", lambda _: pytest.fail("unexpected Commons request")
    )

    count = enrichment.run_source(
        "wikidata",
        _authors(450),
        {},
        max_requests=500,
        offline=False,
        refresh_days=30,
        raw_dir=tmp_path,
    )

    assert count == 3
    assert len(calls) == 3
    assert [query.count("0000-0000-0000-") for query in calls] == [200, 200, 50]


def test_wikidata_request_cap_keeps_completed_chunk_and_reports_progress(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(enrichment, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(enrichment, "OUT", tmp_path / "cache/authors.json")
    authors = _authors(450)
    calls = []

    def sparql(query):
        calls.append(query)
        return {"results": {"bindings": [_sparql_binding(authors[0]["orcid"], authors[0]["name"])]}}

    monkeypatch.setattr(wikidata_photos, "sparql_request", sparql)
    monkeypatch.setattr(wikidata_photos, "commons_request", lambda _: _commons_payload())

    count = enrichment.run_source(
        "wikidata", authors, {}, max_requests=2, offline=False, refresh_days=30, raw_dir=tmp_path
    )

    rows = json.loads((tmp_path / "cache/wikidata/rows.json").read_text(encoding="utf-8"))
    assert count == 2
    assert len(calls) == 1
    assert rows["A0"]["photo"]["url"] == "https://upload.wikimedia.org/thumb.jpg"
    assert "A200" not in rows
    assert (
        "request cap reached; cached progress saved, rerun to continue" in capsys.readouterr().out
    )


def test_wikidata_rows_set_usable_photo_and_pop_unusable_photo(tmp_path, monkeypatch):
    monkeypatch.setattr(enrichment, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(enrichment, "OUT", tmp_path / "cache/authors.json")
    authors = _authors(2)

    def sparql(_query):
        return {"results": {"bindings": [_sparql_binding(authors[0]["orcid"], authors[0]["name"])]}}

    monkeypatch.setattr(wikidata_photos, "sparql_request", sparql)
    monkeypatch.setattr(wikidata_photos, "commons_request", lambda _: _commons_payload())
    source_dir = tmp_path / "cache/wikidata"
    source_dir.mkdir(parents=True)
    (source_dir / "rows.json").write_text(
        json.dumps({"A0": {"profile": {"name": "kept"}}, "A1": {"photo": {"url": "stale"}}}),
        encoding="utf-8",
    )

    enrichment.run_source(
        "wikidata", authors, {}, max_requests=10, offline=False, refresh_days=30, raw_dir=tmp_path
    )

    rows = json.loads((source_dir / "rows.json").read_text(encoding="utf-8"))
    assert rows["A0"] == {
        "profile": {"name": "kept"},
        "photo": {
            "url": "https://upload.wikimedia.org/thumb.jpg",
            "licence": "CC BY 4.0",
            "credit": "Jane Doe",  # the photographer, as build_author_photos.py credits
            "source": "https://commons.wikimedia.org/wiki/File:Portrait.jpg",
        },
    }
    assert "photo" not in rows["A1"]


def test_orcid_profile_strips_contact_email_and_redacts_biography_email():
    profile = enrichment._profile(
        {
            "emails": {"email": [{"email": "private@example.org"}]},
            "biography": {"content": "Contact me at private@example.org for research."},
            "keywords": {"keyword": [{"content": "Microplastics"}]},
            "researcher-urls": {
                "researcher-url": [{"url-name": "Lab", "url": {"value": "https://example.org"}}]
            },
        }
    )
    assert profile["biography"] == "Contact me at [email removed] for research."
    assert profile["keywords"] == ["Microplastics"]
    assert profile["links"] == [{"label": "Lab", "url": "https://example.org"}]
    assert "private@example.org" not in json.dumps(profile)
    assert "emails" not in orcid.strip_sensitive({"emails": {"email": "private@example.org"}})


def test_profile_scrubs_obfuscated_contacts_and_drops_http_links():
    profile = enrichment._profile(
        {
            "biography": {"content": "Write jane [at] example [dot] org; Phone: 415-555-0123"},
            "keywords": {"keyword": [{"content": "Lab jane&#64;example.org"}]},
            "researcher-urls": {
                "researcher-url": [
                    {"url-name": "Old", "url": {"value": "http://example.org"}},
                    {"url-name": "Lab jane@example.org", "url": {"value": "https://example.org"}},
                ]
            },
        }
    )
    assert "jane" not in json.dumps(profile)
    assert profile["biography"] == "Write [email removed]; [email removed]"
    assert profile["keywords"] == ["Lab [email removed]"]
    assert profile["links"] == [{"label": "Lab [email removed]", "url": "https://example.org"}]


def test_datacite_projection_and_wikidata_licence_filter():
    rows = enrichment.parse_datacite(
        {
            "data": [
                {
                    "id": "10.5281/zenodo.1",
                    "attributes": {
                        "doi": "10.5281/zenodo.1",
                        "titles": [{"title": "Ocean particles"}],
                        "publicationYear": "2023",
                        "publisher": "Zenodo",
                        "types": {"resourceType": "Dataset", "resourceTypeGeneral": "Dataset"},
                    },
                }
            ]
        }
    )
    assert rows == [
        {
            "doi": "10.5281/zenodo.1",
            "title": "Ocean particles",
            "year": 2023,
            "publisher": "Zenodo",
            "resourceType": "Dataset",
        }
    ]
    source = "https://commons.wikimedia.org/wiki/File:Portrait.jpg"
    thumb = "https://upload.wikimedia.org/thumb.jpg"
    assert wikidata_photos.is_usable("CC BY", True, thumb, source, "Jane Doe")
    assert not wikidata_photos.is_usable("other", True, thumb, source, "Jane Doe")
    assert not wikidata_photos.is_usable("CC BY", False, thumb, source, "Jane Doe")


def test_funder_extraction_handles_grants_and_funders_shapes():
    assert enrichment.extract_funders(
        [
            {"grants": [{"funder_display_name": "NSF"}, {"funder_display_name": "NOAA"}]},
            {"funders": ["NSF", {"display_name": "EPA"}, {"name": ""}]},
        ]
    ) == ["EPA", "NOAA", "NSF"]


def test_datacite_and_funders_scrub_contacts():
    rows = enrichment.parse_datacite(
        {
            "data": [
                {
                    "attributes": {
                        "doi": "10.1234/data",
                        "titles": [{"title": "Data jane@example.org"}],
                        "publisher": "Call +1 415 555 0123",
                        "types": {"resourceType": "Dataset"},
                    }
                }
            ]
        }
    )
    assert rows[0]["title"] == "Data [email removed]"
    assert rows[0]["publisher"] == "Call [email removed]"
    assert enrichment.extract_funders([{"funders": ["Council jane@example.org"]}]) == [
        "Council [email removed]"
    ]


def test_datacite_request_cap_stops_run_and_uses_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(enrichment, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(enrichment, "OUT", tmp_path / "cache/authors.json")
    pauses = []
    monkeypatch.setattr(enrichment.time, "sleep", pauses.append)
    requested = []

    def fetch(url):
        requested.append(url)
        return {"data": [{"attributes": {"doi": "10.1/data", "titles": [{"title": "Data"}]}}]}

    monkeypatch.setattr(enrichment, "_get_json", fetch)
    authors = [
        {"author_id": f"A{i}", "orcid": f"0000-0000-0000-000{i}", "name": "Author"}
        for i in (1, 2, 3)
    ]
    count = enrichment.run_source(
        "datacite", authors, {}, max_requests=2, offline=False, refresh_days=30, raw_dir=tmp_path
    )
    assert count == 2 and len(requested) == 2
    assert pauses == [1.0, 1.0]
    result = json.loads((tmp_path / "cache/authors.json").read_text(encoding="utf-8"))
    assert len(result["authors"]) == 2


class _Response:
    def __init__(self, body: bytes):
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None


def _urlopen_sequence(monkeypatch, results):
    import urllib.error

    calls = []
    results = iter(results)

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        result = next(results)
        if isinstance(result, int):
            raise urllib.error.HTTPError(request.full_url, result, "status", {}, None)
        if isinstance(result, BaseException):
            raise result
        return _Response(result)

    monkeypatch.setattr(enrichment.urllib.request, "urlopen", fake_urlopen)
    return calls


def test_get_json_retries_reset_connections_and_5xx(monkeypatch):
    calls = _urlopen_sequence(monkeypatch, [ConnectionResetError(), 503, b'{"ok": 1}'])
    sleeps = []
    assert enrichment._get_json("https://example.org/x", sleep=sleeps.append) == {"ok": 1}
    assert len(calls) == 3
    assert sleeps == [2, 8]


def test_get_json_does_not_retry_client_errors(monkeypatch):
    import urllib.error

    import pytest

    calls = _urlopen_sequence(monkeypatch, [404])
    with pytest.raises(urllib.error.HTTPError):
        enrichment._get_json("https://example.org/x", sleep=lambda _: None)
    assert len(calls) == 1
