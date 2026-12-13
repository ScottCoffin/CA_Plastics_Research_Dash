"""GX-5 ranking, publishing and deploy checks using local fixtures."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.build import global_authors, global_seo
from atlas.build.seo import _built_aggregate_paths, build_site
from atlas.publish.r2 import parse_manifest, plan_publish
from scripts import assemble_site, build_global_author_shards, build_global_seo_pages

BASE = "https://plastiverse.live"
ROOT = Path(__file__).resolve().parents[1]
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
ORCID = "https://orcid.org/0000-0000-0000-0001"
NAME = "José </script> & Co"


def _record(aid, works, citations, year):
    return {"author_id": aid, "works_count": works, "cited_by_count": citations, "last_year": year}


def _locations(path):
    return [element.text for element in ET.parse(path).findall(".//s:loc", NS)]


def test_aggregate_page_sitemap_paths_require_activated_registry_and_built_html(tmp_path):
    (tmp_path / "data/global").mkdir(parents=True)
    (tmp_path / "data/global/regions.json").write_text(
        json.dumps(
            {
                "schema_version": "regions-v1",
                "regions": [
                    {"slug": "world", "kind": "world"},
                    {"slug": "africa", "kind": "continent"},
                    {"slug": "unknown", "kind": "continent"},
                    {"slug": "brazil", "kind": "country"},
                ],
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "world").mkdir()
    (tmp_path / "world/index.html").write_text("world", encoding="utf-8")
    (tmp_path / "world/evidence.html").write_text("evidence", encoding="utf-8")
    (tmp_path / "africa").mkdir()
    (tmp_path / "africa/authors.html").write_text("authors", encoding="utf-8")
    assert _built_aggregate_paths(tmp_path) == ["/world/", "/world/evidence", "/africa/authors"]
    (tmp_path / "data/global/regions.json").write_text(
        json.dumps(
            {"schema_version": "regions-v1", "regions": [{"slug": "brazil", "kind": "country"}]}
        ),
        encoding="utf-8",
    )
    assert _built_aggregate_paths(tmp_path) == []


def _suppressions(path, *ids):
    rows = ["kind,id,reason,requested_at,reviewed_by"]
    for item in ids:
        kind = "author" if item.startswith("A") else "work"
        rows.append(f"{kind},https://openalex.org/{item},fixture,2026-11-29,owner")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def _gx3_profile(aid):
    return {
        "author": {
            "author_id": aid,
            "name": NAME,
            "work_count": 4,
            "plastic_citations": 104,
            "orcid": ORCID,
            "top_topics": ["Microplastics"],
            "primary_affiliations": [{"id": "I1", "name": "Example & Institute"}],
            "contact_email": "contact@example.test",
        },
        "works": [
            {
                "work_id": "W1",
                "title": "Ocean & river",
                "year": 2024,
                "cited_by_count": 100,
                "doi": "10.1234/example",
                "abstract": "PRIVATE_ABSTRACT",
                "authors": [{"id": "A900", "name": "Unlisted collaborator"}],
            },
            {"work_id": "W2", "title": "Estuary study", "year": 2025, "cited_by_count": 4},
        ],
    }


def _write_gx3(source, aids):
    count = 8
    objects = {}
    for i in range(count):
        key = global_seo.bundle_key(i)
        path = source / key
        path.parent.mkdir(parents=True, exist_ok=True)
        profiles = {
            aid: _gx3_profile(aid)
            for aid in aids
            if global_authors.author_shard_key(aid, count) == key
        }
        data = json.dumps({"schema": global_authors.SHARD_SCHEMA, "authors": profiles}).encode()
        path.write_bytes(data)
        objects[key] = {"sha256": sha256(data).hexdigest(), "bytes": len(data)}
    (source / "manifest.json").write_text(
        json.dumps(
            {
                "schema": global_authors.MANIFEST_SCHEMA,
                "shard_count": count,
                "author_count": len(aids),
                "objects": objects,
                "generated_at": "2026-11-29T12:00:00Z",
            }
        ),
        encoding="utf-8",
    )


@pytest.fixture
def seo_build(tmp_path, monkeypatch):
    # Small bundles exercise multiple GETs, including a bundle skipped entirely after opt-out.
    monkeypatch.setattr(global_authors, "PROFILES_PER_BUNDLE", 1)
    monkeypatch.setattr(global_seo, "PROFILES_PER_BUNDLE", 1)
    records = tmp_path / "author_records.parquet"
    rows = [_record(f"A{i}", 4, 100 + i, 2025) for i in range(1, 4)]
    pq.write_table(pa.Table.from_pylist(rows), records)
    _write_gx3(tmp_path / "author_shards", [row["author_id"] for row in rows])
    suppressions = _suppressions(tmp_path / "suppressions.csv", "A3", "W2")
    assert (
        build_global_author_shards.main(
            ["--seo-only", "--partition", str(tmp_path), "--suppressions", str(suppressions)]
        )
        == 0
    )
    output = tmp_path / "author_seo_shards"
    raw = (output / "manifest.json").read_bytes()
    parsed = parse_manifest(raw)
    assert json.loads(raw)["ranked_ids"] == ["A2", "A1"]
    assert plan_publish(parsed, None).write_count == 3
    assert plan_publish(parsed, parsed).write_count == 0
    site = tmp_path / "site"
    build_site(site)
    return site, output, suppressions


def test_rank_by_works_then_total_citations_then_year_then_author_id():
    rows = [
        _record("A10", 4, 5, 2024),
        _record("A20", 4, 5, 2024),
        _record("A1", 4, 5, 2023),
        _record("A2", 4, 4, 2025),
        _record("A3", 5, 1, 2020),
        _record("A4", 8, 0, 2025),  # opted out
        _record("A5", 2, 100, 2025),  # below GX-3 threshold
        _record("A6", 4, None, None),
        _record("A8", 4, 5, None),
        _record("A3", 5, 1, 2020),  # duplicate source row collapses to one page
    ]
    expected = ["A3", "A10", "A20", "A1", "A8", "A2", "A6"]
    assert global_authors.rank_seo_authors(iter(rows), frozenset({"A4"})) == expected
    assert global_authors.rank_seo_authors(reversed(rows), frozenset({"A4"})) == expected


def test_build_pages_and_check_current_opt_outs(seo_build, monkeypatch):
    site, output, suppressions = seo_build
    body = (output / global_seo.bundle_key(0)).read_text(encoding="utf-8")
    assert all(
        text not in body
        for text in ("contact@example.test", "PRIVATE_ABSTRACT", "Unlisted collaborator", "W2")
    )
    regional = _locations(site / "sitemap.xml")
    expert_sitemap = site / "sitemap-experts.xml"
    ca_only = site / "california" / "experts" / "A1" / "index.html"
    ca_only.parent.mkdir(parents=True)
    ca_only.write_text(
        '<link rel="canonical" href="https://plastiverse.live/california/experts/A1/">',
        encoding="utf-8",
    )
    expert_root = ET.parse(expert_sitemap).getroot()
    url_node = ET.SubElement(expert_root, f"{{{NS['s']}}}url")
    ET.SubElement(url_node, f"{{{NS['s']}}}loc").text = f"{BASE}/california/experts/A1/"
    expert_sitemap.write_bytes(ET.tostring(expert_root, encoding="utf-8", xml_declaration=True))
    california = site / "california" / "experts" / "A2" / "index.html"
    california.parent.mkdir(parents=True)
    california.write_text("California page", encoding="utf-8")
    _suppressions(suppressions, "A3", "A1")
    reads = []

    def fetch(key):
        reads.append(key)
        return (output / key).read_bytes()

    monkeypatch.setattr(build_global_seo_pages, "fetch_object", fetch)
    assert (
        build_global_seo_pages.main(["--site", str(site), "--suppressions", str(suppressions)]) == 0
    )
    assert reads == ["manifest.json", global_seo.bundle_key(0)]
    assert not (site / "authors" / "A1").exists()
    assert not (site / "authors" / "A3").exists()
    ca_only_html = ca_only.read_text(encoding="utf-8")
    assert (
        '<link rel="canonical" href="https://plastiverse.live/california/experts/A1/">'
        in ca_only_html
    )
    assert 'name="robots" content="noindex' not in ca_only_html
    assert f"{BASE}/california/experts/A1/" in _locations(expert_sitemap)
    ca_html = california.read_text(encoding="utf-8")
    assert '<meta name="robots" content="noindex, nofollow">' in ca_html
    assert (
        '<meta http-equiv="refresh" content="0;url=https://plastiverse.live/authors/A2/?scope=california">'
        in ca_html
    )
    assert 'rel="canonical"' not in ca_html
    assert 'href="https://plastiverse.live/authors/A2/?scope=california"' in ca_html
    canonical = f"{BASE}/authors/A2/"
    html = (site / "authors" / "A2" / "index.html").read_text(encoding="utf-8")
    assert f'<link rel="canonical" href="{canonical}">' in html
    assert html.count('property="og:type"') == 1
    assert 'property="og:type" content="profile"' in html
    assert html.count('property="og:image"') == 1
    assert html.count('name="twitter:card"') == 1
    assert 'name="twitter:card" content="summary_large_image"' in html
    assert 'href="#author-profile-root">Jump to the interactive profile</a>' in html
    assert 'href="../../assets/pv-profile.css"' in html
    assert 'href="../../assets/author_profile.css"' in html
    assert 'href="../../assets/author_works_table.css"' in html
    assert 'data-author-profile data-author-id="A2"' in html
    assert 'data-works-table="../../assets/author_works_table.js"' in html
    assert '<script type="module" src="../../assets/author_page.js"></script>' in html
    assert "<style" not in html and "style=" not in html
    assert "Ocean &amp; river" in html and "Estuary study" not in html
    assert "PRIVATE_ABSTRACT" not in html and "contact@example.test" not in html
    assert "https://doi.org/10.1234/example" in html
    data = html.split('<script type="application/ld+json">')[1].split("</script>")[0]
    assert json.loads(data) == {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": NAME,
        "url": canonical,
        "sameAs": ["https://openalex.org/A2", ORCID],
        "affiliation": [{"@type": "Organization", "name": "Example & Institute"}],
        "knowsAbout": ["Microplastics"],
    }
    from scripts.check_s3_8 import check_page

    assert check_page(site / "authors" / "A2" / "index.html", BASE, "Person") == []
    assert _locations(site / "sitemap-authors-1.xml") == [canonical]
    assert f"{BASE}/california/experts/A2/" not in _locations(expert_sitemap)
    author_routes = [
        url
        for sitemap in site.glob("sitemap*.xml")
        if sitemap.name != "sitemap.xml"
        for url in _locations(sitemap)
        if url.endswith("/authors/A2/") or url.endswith("/california/experts/A2/")
    ]
    assert author_routes == [canonical]
    for sitemap in site.glob("sitemap*.xml"):
        if sitemap.name == "sitemap.xml":
            continue
        for url in _locations(sitemap):
            if "/california/experts/" in url:
                aid = url.rstrip("/").rsplit("/", 1)[-1]
                page = site / "california" / "experts" / aid / "index.html"
                assert 'name="robots" content="noindex' not in page.read_text(encoding="utf-8")
    assert _locations(site / "sitemap.xml") == [*regional, f"{BASE}/sitemap-authors-1.xml"]


def test_canonical_author_assets_survive_site_assembly(tmp_path):
    site = tmp_path / "site"
    dist = tmp_path / "dist"
    out = tmp_path / "assembled"
    for root in (site, dist):
        (root / "assets").mkdir(parents=True)
    (site / "authors" / "A77").mkdir(parents=True)
    (site / "authors" / "A77" / "index.html").write_text(
        global_seo.render_page(
            {
                "author_id": "A77",
                "name": "Fixture",
                "works_count": 3,
                "citations": None,
                "orcid": None,
                "affiliations": [],
                "topics": [],
                "works": [],
            },
            BASE,
        ),
        encoding="utf-8",
    )
    for name in ("pv-profile.css", "author_profile.css", "author_profile.js", "author_page.js"):
        (site / "assets" / name).write_bytes((ROOT / "site" / "assets" / name).read_bytes())
    (dist / "index.html").write_text("<html><head></head><body></body></html>", encoding="utf-8")
    (dist / "california").mkdir()
    (dist / "california" / "index.html").write_text(
        "<html><head></head><body></body></html>", encoding="utf-8"
    )
    (dist / "assets" / "author_works_table.js").write_text("fixture", encoding="utf-8")
    (dist / "assets" / "author_works_table.css").write_text("fixture", encoding="utf-8")
    assert assemble_site.main(["--site", str(site), "--dist", str(dist), "--out", str(out)]) == 0
    html = (out / "authors" / "A77" / "index.html").read_text(encoding="utf-8")
    for target in (
        "../../assets/pv-profile.css",
        "../../assets/author_profile.css",
        "../../assets/author_works_table.css",
        "../../assets/author_page.js",
    ):
        assert f'href="{target}"' in html or f'src="{target}"' in html
        assert ((out / "authors" / "A77") / target).resolve().is_file()
    table_target = "../../assets/author_works_table.js"
    assert f'data-works-table="{table_target}"' in html
    assert ((out / "authors" / "A77") / table_target).resolve().is_file()
    profile_module = (out / "authors" / "A77" / "../../assets/author_profile.js").resolve()
    assert profile_module.is_file()
    assert 'from "./author_profile.js"' in (out / "assets" / "author_page.js").read_text(
        encoding="utf-8"
    )


def test_sitemap_shards_split_at_10000(tmp_path):
    urls = [f"{BASE}/authors/A{i}/" for i in range(10_001)]
    filenames, size = global_seo.write_author_sitemaps(tmp_path, urls)
    assert filenames == ["sitemap-authors-1.xml", "sitemap-authors-2.xml"]
    assert _locations(tmp_path / filenames[0]) == urls[:10_000]
    assert _locations(tmp_path / filenames[1]) == urls[10_000:]
    assert size == sum((tmp_path / name).stat().st_size for name in filenames)


def test_rank_and_bundles_cover_all_eligible_authors_past_old_cap():
    rows = [_record(f"A{i}", 3, 0, 2020) for i in range(20_001)]
    assert len(global_authors.rank_seo_authors(rows, frozenset())) == 20_001


def test_fetch_failure_skips_all_pages_even_after_a_good_bundle(seo_build, monkeypatch, caplog):
    site, output, suppressions = seo_build
    args = ["--site", str(site), "--suppressions", str(suppressions)]
    regional_sitemap = (site / "sitemap.xml").read_bytes()
    assert build_global_seo_pages.main([*args, "--local-shards", str(output)]) == 0
    assert (site / "authors" / "A2" / "index.html").exists()

    def fetch(key):
        if key == global_seo.bundle_key(1):
            raise TimeoutError("fixture timeout")
        return (output / key).read_bytes()

    monkeypatch.setattr(build_global_seo_pages, "fetch_object", fetch)
    assert build_global_seo_pages.main(args) == 0
    assert "Global author SEO pages skipped: fixture timeout" in caplog.text
    assert not (site / "authors").exists()
    assert not list(site.glob("sitemap-authors-*.xml"))
    assert (site / "sitemap.xml").read_bytes() == regional_sitemap
    assert (site / "sitemap-experts.xml").exists()


def test_collision_guards_reject_unsafe_ids_and_an_existing_authors_route(seo_build):
    site, _, suppressions = seo_build
    with pytest.raises(ValueError, match="invalid OpenAlex"):
        global_seo.author_path("../california/experts/A1")
    other = site / "authors" / "index.html"
    other.parent.mkdir()
    other.write_text("Existing route", encoding="utf-8")

    def unexpected(key):
        pytest.fail(f"unexpected fetch of {key}")

    with pytest.raises(ValueError, match="replace an existing route"):
        global_seo.build_global_site(site, suppressions, fetch=unexpected)
    assert other.read_text(encoding="utf-8") == "Existing route"
