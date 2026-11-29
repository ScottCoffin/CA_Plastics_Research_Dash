from __future__ import annotations

import json

from atlas.ingest import orcid, wikidata_photos
from scripts import fetch_global_author_enrichment as enrichment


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
    assert wikidata_photos.is_usable("CC BY", True, "https://upload.wikimedia.org/thumb.jpg")
    assert not wikidata_photos.is_usable("other", True, "https://upload.wikimedia.org/thumb.jpg")
    assert not wikidata_photos.is_usable("CC BY", False, "https://upload.wikimedia.org/thumb.jpg")


def test_funder_extraction_handles_grants_and_funders_shapes():
    assert enrichment.extract_funders(
        [
            {"grants": [{"funder_display_name": "NSF"}, {"funder_display_name": "NOAA"}]},
            {"funders": ["NSF", {"display_name": "EPA"}, {"name": ""}]},
        ]
    ) == ["EPA", "NOAA", "NSF"]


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
