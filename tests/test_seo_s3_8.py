"""Tests for the S3.8 static SEO pages and sitemaps (synthetic fixtures only)."""

from __future__ import annotations

import html as html_module
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from atlas.build.assemble import home_head_extras
from atlas.build.seo import (
    _doi_url,
    _orcid_url,
    _ror_url,
    build_site,
    is_safe_id,
)

BASE = "https://plastiverse.live"


def test_california_home_social_text_names_the_evidence_map(tmp_path: Path) -> None:
    classic = tmp_path / "index.html"
    classic.write_text(
        '<html><head><title>Classic</title><link rel="canonical" href="https://plastiverse.live/">'
        '<meta property="og:title" content="CA Plastics Research Atlas">'
        '<meta property="og:description" content="A static atlas of plastic-related research.">'
        "</head><body></body></html>",
        encoding="utf-8",
    )
    head = home_head_extras(classic)
    assert '<meta property="og:title" content="Plastiverse Live">' in head
    assert "A static evidence map of plastic-related research." in head
    assert "CA Plastics Research Atlas" not in head


SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
NAME_WITH_MARKUP = "Ana <script>alert(1)</script> & Co"


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _make_site(tmp_path: Path) -> Path:
    site = tmp_path / "site"
    data = site / "data" / "california"
    authors = [
        {
            "author_id": "A1",
            "name": NAME_WITH_MARKUP,
            "orcid": "https://orcid.org/0000-0001-0000-0001",
            "primary_affiliations": ["UC Davis & Partners"],
            "domain_tags": ["analytical_methods", "air", "made_up_tag"],
            "work_count": 3,
            "ca_works_count": 3,
            "plastic_works_count": 2,
            "plastic_citations": 40,
            "current_in_ca": True,
            "last_ca_year": 2024,
        },
        {
            "author_id": "A2",
            "name": "Ben Lee",
            "orcid": "",
            "primary_affiliations": ["Oregon State University"],
            "domain_tags": [],
            "work_count": 1,
            "ca_works_count": 0,
            "plastic_works_count": 0,
            "plastic_citations": 0,
            "current_in_ca": False,
            "last_ca_year": 2019,
        },
        {"author_id": "../escape", "name": "Bad path"},
        {"author_id": "A3 space", "name": "Bad space"},
    ]
    _write_json(data / "index.json", {"authors": authors, "works": []})
    _write_json(
        data / "authors" / "A1.json",
        {
            "author": {"author_id": "A1", "email": "someone@example.org"},
            "works": [
                {
                    "title": "Microplastics in soil",
                    "doi": "https://doi.org/10.1000/xyz",
                    "year": 2022,
                    "journal": "Journal One",
                    "plastic_related": True,
                    "cited_by_count": 30,
                    "abstract": "SECRET ABSTRACT TEXT",
                },
                {
                    "title": "Unrelated study",
                    "doi": "10.1000/unrelated",
                    "year": 2021,
                    "journal": "Journal Two",
                    "plastic_related": False,
                    "cited_by_count": 999,
                },
                {
                    "title": "Plastic in air",
                    "doi": "10.2000/bare",
                    "year": 2023,
                    "journal": None,
                    "plastic_related": True,
                    "cited_by_count": 5,
                },
            ],
        },
    )
    _write_json(
        data / "institutions.json",
        {
            "institutions": [
                {
                    "inst_id": "I1",
                    "name": "Calif Lab",
                    "city": "Sacramento",
                    "atlas_type": "state-agency",
                    "work_count": 5,
                    "ca_flag": True,
                    "ror": "04vnq7t77",
                    "top_experts": [
                        {"author_id": "A1", "name": NAME_WITH_MARKUP},
                        {"author_id": "MISSING", "name": "Not in index"},
                    ],
                },
                {"inst_id": "I2", "name": "Outside", "work_count": 9, "ca_flag": False},
                {"inst_id": "I3", "name": "Empty", "work_count": 0, "ca_flag": True},
                {"inst_id": "../bad", "name": "Bad", "work_count": 4, "ca_flag": True},
            ]
        },
    )
    _write_json(data / "build_metadata.json", {"generated_at": "2026-11-13T16:30:47+00:00"})
    (site / "assets").mkdir(parents=True, exist_ok=True)
    (site / "assets" / "topics.js").write_text(
        "const TOPICS = {\n"
        '  analytical_methods: { label: "Analytical methods", color: "#eda100", order: 4 },\n'
        '  air: { label: "Air & atmosphere", color: "#e34948", order: 8 }\n'
        "};\n",
        encoding="utf-8",
    )
    return site


@pytest.fixture
def built(tmp_path: Path) -> tuple[Path, dict[str, int]]:
    site = _make_site(tmp_path)
    counts = build_site(site, BASE)
    return site, counts


def _jsonld(html: str) -> dict:
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    assert len(blocks) == 1
    return json.loads(blocks[0])


def test_builds_expert_and_institution_pages_and_skips_bad_ids(built) -> None:
    site, counts = built
    assert counts["experts"] == 2
    assert counts["institutions"] == 1
    assert sorted(p.name for p in (site / "california" / "experts").iterdir()) == ["A1", "A2"]
    assert sorted(p.name for p in (site / "california" / "institutions").iterdir()) == ["I1"]
    assert not (site / "escape").exists()
    assert (site / "california" / "experts" / "A1" / "index.html").is_file()


def test_escapes_names_and_keeps_jsonld_parseable(built) -> None:
    site, _ = built
    html = (site / "california" / "experts" / "A1" / "index.html").read_text(encoding="utf-8")
    assert "<script>alert" not in html
    assert "&lt;script&gt;" in html
    assert "&amp; Partners" in html
    assert html.count("</script>") == 1
    data = _jsonld(html)
    assert data["@type"] == "Person"
    assert data["name"] == NAME_WITH_MARKUP
    assert data["knowsAbout"] == ["Analytical methods", "Air & atmosphere", "Made up tag"]
    assert data["sameAs"] == [
        "https://orcid.org/0000-0001-0000-0001",
        "https://openalex.org/A1",
    ]


def test_head_tags_are_unique_and_canonical_is_absolute(built) -> None:
    site, _ = built
    html = (site / "california" / "experts" / "A1" / "index.html").read_text(encoding="utf-8")
    assert html.count("<title>") == 1
    assert '<html lang="en">' in html
    assert html.count('<meta name="description"') == 1
    assert '<link rel="canonical" href="https://plastiverse.live/california/experts/A1/">' in html
    assert 'name="twitter:card" content="summary_large_image"' in html
    assert html.count('property="og:image"') == 1
    assert 'property="og:image:width" content="1200"' in html
    for key in (
        "og:type",
        "og:site_name",
        "og:title",
        "og:description",
        "og:url",
        "og:image:width",
        "og:image:height",
        "og:image:alt",
    ):
        assert html.count(f'property="{key}"') == 1, key
    assert 'property="og:image" content="https://plastiverse.live/assets/social_card.jpg"' in html
    description = re.search(r'<meta name="description" content="([^"]*)"', html)
    assert description is not None
    assert len(html_module.unescape(description.group(1))) <= 160


def test_seo_brand_assets_follow_a_prefixed_deployment_base(tmp_path: Path) -> None:
    site = _make_site(tmp_path)
    prefix = "https://example.org/research"
    build_site(site, prefix)
    html = (site / "california" / "experts" / "A1" / "index.html").read_text(encoding="utf-8")
    assert 'href="../../../assets/pv-profile.css"' in html
    assert 'src="../../../assets/landing/logo_282.webp"' in html
    assert f'href="{prefix}" aria-label="Plastiverse Live home"' in html
    assert "fonts/SchibstedGrotesk" not in html
    assert "<style>" not in html


def test_expert_page_links_app_and_works_without_leaking_data(built) -> None:
    site, _ = built
    html = (site / "california" / "experts" / "A1" / "index.html").read_text(encoding="utf-8")
    assert "https://plastiverse.live/california/expert.html#author=A1" in html
    assert "Open the interactive profile" in html
    assert "Microplastics in soil" in html
    assert 'href="https://doi.org/10.1000/xyz"' in html
    assert "https://doi.org/10.2000/bare" in html
    assert "Unrelated study" not in html
    assert "someone@example.org" not in html
    assert "SECRET ABSTRACT" not in html
    assert "abstract" not in html.lower()


def test_outside_california_line_only_for_non_ca_experts(built) -> None:
    site, _ = built
    outside = (site / "california" / "experts" / "A2" / "index.html").read_text(encoding="utf-8")
    inside = (site / "california" / "experts" / "A1" / "index.html").read_text(encoding="utf-8")
    assert "Now outside California (last California affiliation 2019)" in outside
    assert "Now outside California" not in inside


def test_institution_page_links_only_known_experts_and_uses_ror(built) -> None:
    site, _ = built
    html = (site / "california" / "institutions" / "I1" / "index.html").read_text(encoding="utf-8")
    assert html.count("<title>") == 1
    assert 'href="https://plastiverse.live/california/experts/A1/"' in html
    assert "MISSING" not in html
    data = _jsonld(html)
    assert data["@type"] == "Organization"
    assert data["sameAs"] == ["https://ror.org/04vnq7t77"]
    assert data["address"] == {"@type": "PostalAddress", "addressLocality": "Sacramento"}


def test_sitemap_index_and_children(built) -> None:
    site, _ = built
    index = ET.parse(site / "sitemap.xml").getroot()
    index_locs = [el.text for el in index.iter(f"{SITEMAP_NS}loc")]
    assert index_locs == [
        f"{BASE}/sitemap-pages.xml",
        f"{BASE}/sitemap-experts.xml",
        f"{BASE}/sitemap-institutions.xml",
    ]
    pages = ET.parse(site / "sitemap-pages.xml").getroot()
    page_locs = [el.text for el in pages.iter(f"{SITEMAP_NS}loc")]
    assert f"{BASE}/" in page_locs
    assert f"{BASE}/california/evidence" in page_locs
    assert f"{BASE}/california/topics" in page_locs
    assert f"{BASE}/california/about" in page_locs
    assert f"{BASE}/california/network" in page_locs
    assert f"{BASE}/explore" in page_locs
    assert f"{BASE}/about" in page_locs
    assert f"{BASE}/methods" in page_locs
    assert f"{BASE}/author" not in page_locs
    # The Framework app is the root (H16); /app/ paths are redirect stubs, never listed.
    assert not any("/app/" in loc for loc in page_locs)
    assert not any("grants.html" in loc or "feed.xml" in loc for loc in page_locs)
    experts = ET.parse(site / "sitemap-experts.xml").getroot()
    assert [el.text for el in experts.iter(f"{SITEMAP_NS}loc")] == [
        f"{BASE}/california/experts/A1/",
        f"{BASE}/california/experts/A2/",
    ]
    institutions = ET.parse(site / "sitemap-institutions.xml").getroot()
    locs = [el.text for el in institutions.iter(f"{SITEMAP_NS}loc")]
    assert locs == [f"{BASE}/california/institutions/I1/"]
    lastmods = [el.text for el in experts.iter(f"{SITEMAP_NS}lastmod")]
    assert lastmods == ["2026-11-13", "2026-11-13"]


def test_sitemap_escapes_and_stays_absolute(built) -> None:
    site, _ = built
    for name in ("sitemap-pages.xml", "sitemap-experts.xml", "sitemap-institutions.xml"):
        root = ET.parse(site / name).getroot()
        for loc in root.iter(f"{SITEMAP_NS}loc"):
            assert loc.text is not None and loc.text.startswith(f"{BASE}/")


def test_sitemap_includes_activated_aggregate_topics(tmp_path: Path) -> None:
    site = _make_site(tmp_path)
    _write_json(
        site / "data" / "global" / "regions.json",
        {
            "regions": [
                {
                    "slug": "world",
                    "kind": "world",
                    "views": ["index", "topics"],
                }
            ]
        },
    )
    (site / "world").mkdir(parents=True)
    (site / "world" / "topics.html").write_text("topics", encoding="utf-8")
    build_site(site, BASE)
    pages = ET.parse(site / "sitemap-pages.xml").getroot()
    locs = [el.text for el in pages.iter(f"{SITEMAP_NS}loc")]
    assert f"{BASE}/world/topics" in locs


def test_sitemap_includes_built_country_views_and_modules_but_not_utility_or_california_duplicates(
    tmp_path: Path,
) -> None:
    site = _make_site(tmp_path)
    _write_json(
        site / "data" / "global" / "regions.json",
        {
            "regions": [
                {
                    "slug": "kenya",
                    "kind": "country",
                    "views": ["index", "evidence", "authors", "institutions", "network", "topics"],
                    "modules": [
                        ["Monitoring", "monitoring"],
                        ["Funding", "funding"],
                        ["Resources", "resources"],
                    ],
                },
                {
                    "slug": "california",
                    "kind": "country",
                    "views": ["index", "evidence", "topics"],
                    "modules": [["Monitoring", "monitoring"]],
                },
            ]
        },
    )
    built = (
        "index",
        "evidence",
        "authors",
        "institutions",
        "network",
        "topics",
        "monitoring",
        "resources",
        "institution",
        "search",
        "about",
        "glossary",
    )
    for slug in ("kenya", "california"):
        (site / slug).mkdir(parents=True)
        for view in built:
            filename = "index.html" if view == "index" else f"{view}.html"
            (site / slug / filename).write_text(view, encoding="utf-8")

    build_site(site, BASE)
    pages = ET.parse(site / "sitemap-pages.xml").getroot()
    locs = [element.text for element in pages.iter(f"{SITEMAP_NS}loc")]
    kenya_urls = [
        f"{BASE}/kenya/",
        f"{BASE}/kenya/evidence",
        f"{BASE}/kenya/authors",
        f"{BASE}/kenya/institutions",
        f"{BASE}/kenya/network",
        f"{BASE}/kenya/topics",
        f"{BASE}/kenya/about",
        f"{BASE}/kenya/monitoring",
        f"{BASE}/kenya/resources",
    ]
    assert all(url in locs for url in kenya_urls)
    assert locs[-len(kenya_urls) :] == kenya_urls
    assert f"{BASE}/kenya/funding" not in locs
    assert f"{BASE}/kenya/institution" not in locs
    assert f"{BASE}/kenya/search" not in locs
    assert f"{BASE}/kenya/glossary" not in locs
    assert locs.count(f"{BASE}/california/") == 1
    assert locs.count(f"{BASE}/california/evidence") == 1
    assert locs.count(f"{BASE}/california/monitoring") == 1


def test_rejects_non_https_base(tmp_path: Path) -> None:
    site = _make_site(tmp_path)
    with pytest.raises(ValueError):
        build_site(site, "http://plastiverse.live")


def test_id_and_url_normalisers() -> None:
    assert is_safe_id("A5000014168")
    assert is_safe_id("CAAG-OEHHA")
    assert not is_safe_id("../x")
    assert not is_safe_id("a b")
    assert not is_safe_id("")
    assert _doi_url("10.1/abc") == "https://doi.org/10.1/abc"
    assert _doi_url("https://doi.org/10.1/abc") == "https://doi.org/10.1/abc"
    assert _doi_url("javascript:alert(1)") is None
    assert _orcid_url("https://orcid.org/0000-0001-0000-0001") is not None
    assert _orcid_url("https://example.org/x") is None
    assert _ror_url("04vnq7t77") == "https://ror.org/04vnq7t77"
    assert _ror_url("") is None


NET_NAME = "Land <Test> Consortium & Co"
NET_URL = "https://consortium.example/home"
NET_DISCLOSURE = "The Atlas owner is a listed contributor to this consortium."
NET_LINK = '<a href="https://consortium.example/home">Land &lt;Test&gt; Consortium &amp; Co</a>'


def _network_payload(**changes: object) -> dict:
    network: dict[str, object] = {
        "id": "NET-9",
        "name": NET_NAME,
        "url": NET_URL,
        "steward": "Steward Org",
        "steward_source": "https://consortium.example/about",
        "description": "Describes <b>the</b> network.",
        "description_source": NET_URL,
        "focus_areas": ["Health"],
        "related_links": [],
        "host_institution_ids": ["I1"],
        "member_institution_ids": ["I4"],
        "listed_contributor_count": 1,
        "roster_as_of": "2026-10-29",
        "atlas_contributors": [],
        "logo": {"path": "assets/networks/test.png", "alt": "Test logo"},
        "disclosure": NET_DISCLOSURE,
    }
    network.update(changes)
    return {
        "schema_version": "net1.v1",
        "source": "config/research_networks.yml",
        "networks": [network],
    }


def _site_with_networks(tmp_path: Path, payload: dict | None = None) -> Path:
    site = _make_site(tmp_path)
    institutions = site / "data" / "california" / "institutions.json"
    data = json.loads(institutions.read_text(encoding="utf-8"))
    data["institutions"].append(
        {"inst_id": "I4", "name": "Member Lab", "city": "Davis", "work_count": 2, "ca_flag": True}
    )
    _write_json(institutions, data)
    if payload is not None:
        _write_json(site / "data" / "california" / "research_networks.json", payload)
    build_site(site, BASE)
    return site


def test_host_institution_page_shows_network_disclosure_and_sub_organization(tmp_path) -> None:
    site = _site_with_networks(tmp_path, _network_payload())
    html = (site / "california" / "institutions" / "I1" / "index.html").read_text(encoding="utf-8")
    assert "<h2>Research networks</h2>" in html
    assert f"<li>{NET_LINK} — hosted here</li>" in html
    assert f"<p>Disclosure: {NET_DISCLOSURE}</p>" in html
    assert html.index("Research networks") < html.index("Top authors")
    assert _jsonld(html)["subOrganization"] == [
        {
            "@type": "Organization",
            "name": NET_NAME,
            "url": NET_URL,
            "description": "Describes <b>the</b> network.",
            "logo": f"{BASE}/assets/networks/test.png",
        }
    ]


def test_member_institution_page_points_to_host_without_sub_organization(tmp_path) -> None:
    site = _site_with_networks(tmp_path, _network_payload())
    html = (site / "california" / "institutions" / "I4" / "index.html").read_text(encoding="utf-8")
    assert "<h2>Research networks</h2>" in html
    assert f"<li>{NET_LINK} — researchers here are listed contributors</li>" in html
    assert "hosted here" not in html
    assert f"<p>Disclosure: {NET_DISCLOSURE}</p>" in html
    assert "subOrganization" not in _jsonld(html)


def test_no_networks_file_leaves_institution_page_unchanged(tmp_path) -> None:
    site = _site_with_networks(tmp_path)
    html = (site / "california" / "institutions" / "I1" / "index.html").read_text(encoding="utf-8")
    assert "Research networks" not in html
    assert "Disclosure" not in html
    assert "subOrganization" not in _jsonld(html)


def test_unsafe_network_url_is_not_shown(tmp_path) -> None:
    payload = _network_payload(url="http://consortium.example/home")
    site = _site_with_networks(tmp_path, payload)
    html = (site / "california" / "institutions" / "I1" / "index.html").read_text(encoding="utf-8")
    assert "Research networks" not in html
    assert "subOrganization" not in _jsonld(html)


def test_unsafe_logo_path_is_left_out_of_sub_organization(tmp_path) -> None:
    payload = _network_payload()
    payload["networks"][0]["logo"]["path"] = "../secret.png"
    site = _site_with_networks(tmp_path, payload)
    html = (site / "california" / "institutions" / "I1" / "index.html").read_text(encoding="utf-8")
    assert NET_LINK in html
    card = _jsonld(html)["subOrganization"][0]
    assert card["name"] == NET_NAME
    assert "logo" not in card


def test_abstract_guard_ignores_dois_but_not_prose(tmp_path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "check_s3_8", Path(__file__).resolve().parents[1] / "scripts" / "check_s3_8.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    doi = "https://doi.org/10.1164/ajrccm.2025.211.abstracts.a1093"
    strip = module.URL_OR_DOI.sub
    assert "abstract" not in strip(" ", f'<a href="{doi}">10.1164/x.abstracts.1</a>')
    assert "abstract" in strip(" ", "<p>Abstract: microplastics in soil</p>").lower()
    venue = (
        '<span class="muted">2026 · EGU General Assembly Conference Abstracts · 0 citations</span>'
    )
    title = '<span data-public-text="quoted">Book of abstracts</span>'
    meta = module.WORK_METADATA.sub
    assert "abstract" not in meta(" ", venue + title).lower()
    assert "abstract" in meta(" ", venue + "<p>Abstract: leaked</p>").lower()
