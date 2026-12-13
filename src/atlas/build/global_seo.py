"""Project GX-3 profiles into compact GX-5 bundles and build the Pages output."""

from __future__ import annotations

import json
import logging
import re
import shutil
from collections.abc import Callable
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.request import Request, urlopen

from atlas.build.curation import load_suppressions
from atlas.build.seo import (
    DEFAULT_BASE_URL,
    DISCLAIMER,
    _clip,
    _doi_url,
    _int,
    _json_ld,
    _normalise_base,
    _orcid_url,
    _text,
    _urlset,
    _write,
    esc,
    global_sitemap_index,
    reconcile_global_author_pages,
)
from atlas.publish.r2 import Manifest, PublishError, parse_manifest

PROFILES_PER_BUNDLE = 1_000
URLS_PER_SITEMAP = 10_000
INDEX_SCHEMA = "gx5-seo-index-v1"
BUNDLE_SCHEMA = "gx5-seo-bundle-v1"
R2_BASE_URL = "https://data.plastiverse.live/gx3/seo/"
USER_AGENT = "PlastiverseLive/1.0 (+https://plastiverse.live)"
AUTHOR_DIR = "authors"
AUTHOR_ID = re.compile(r"A[0-9]+")
OUTPUT_MARKER = ".gx5"
MAX_OBJECT_BYTES = 8 * 1024 * 1024
LOG = logging.getLogger(__name__)


def bundle_key(index: int) -> str:
    """Use the R2 publisher's existing manifest key format within the GX-5 prefix."""
    return f"authors/{index >> 4:02x}/{index:03x}.json"


def checked_object(fetch: Callable[[str], bytes], manifest: Manifest, key: str) -> bytes:
    info = manifest.objects[key]
    data = fetch(key)
    if len(data) != info.bytes or sha256(data).hexdigest() != info.sha256:
        raise ValueError(f"{key} differs from its manifest")
    return data


def project_profile(profile: dict[str, Any], suppressed_works: frozenset[str]) -> dict[str, Any]:
    """Keep the public fields used by the page and cap the size of variable text."""
    author = profile["author"]
    affiliations = [
        _text(item["name"])[:140]
        for item in author.get("primary_affiliations", [])
        if item.get("name")
    ]
    topics = [_text(item)[:100] for item in author.get("top_topics", []) if item]
    orcid = _orcid_url(author.get("orcid"))
    works = sorted(
        (
            work
            for work in profile["works"]
            if work["work_id"] not in suppressed_works and work.get("title")
        ),
        key=lambda work: (
            -_int(work.get("cited_by_count")),
            -_int(work.get("year")),
            work["work_id"],
        ),
    )[:3]
    return {
        "author_id": author["author_id"],
        "name": _text(author.get("name"))[:160] or author["author_id"],
        "affiliations": affiliations[:3],
        "topics": topics[:5],
        "orcid": orcid if orcid and len(orcid) <= 80 else None,
        "works_count": author["work_count"],
        "citations": author.get("plastic_citations"),
        "works": [
            {
                "id": work["work_id"],
                "title": _text(work["title"])[:240],
                "year": work.get("year"),
                "doi": _doi_url(work.get("doi")) if len(_text(work.get("doi"))) <= 250 else None,
            }
            for work in works
        ],
    }


def author_path(author_id: str) -> str:
    if not isinstance(author_id, str) or not AUTHOR_ID.fullmatch(author_id):
        raise ValueError("invalid OpenAlex author ID")
    return f"/{AUTHOR_DIR}/{author_id}/"


def render_page(
    profile: dict[str, Any], base: str, suppressed_works: frozenset[str] = frozenset()
) -> str:
    aid, name = profile["author_id"], profile["name"]
    canonical = f"{base}{author_path(aid)}"
    openalex = f"https://openalex.org/{aid}"
    orcid = _orcid_url(profile.get("orcid"))
    affiliations, topics = profile["affiliations"], profile["topics"]
    schema = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": name,
        "url": canonical,
        "sameAs": [url for url in (openalex, orcid) if url],
    }
    if affiliations:
        schema["affiliation"] = [{"@type": "Organization", "name": item} for item in affiliations]
    if topics:
        schema["knowsAbout"] = topics

    summary = f"{profile['works_count']:,} works matching the global plastics query"
    if profile.get("citations") is not None:
        summary += f" and {profile['citations']:,} citations to those works"
    title = f"{name} | Plastiverse Live"
    description = _clip(f"{name}. {summary}.")
    parts = [
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{esc(title)}</title>",
        f'<meta name="description" content="{esc(description)}">',
        f'<link rel="canonical" href="{esc(canonical)}">',
        '<meta property="og:type" content="profile">',
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(description)}">',
        f'<meta property="og:url" content="{esc(canonical)}">',
        '<meta property="og:site_name" content="Plastiverse Live">',
        '<meta property="og:image" content="https://plastiverse.live/assets/social_card.jpg">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta property="og:image:alt" content="Plastiverse Live: plastics research evidence map">',
        '<meta name="twitter:card" content="summary_large_image">',
        '<link rel="stylesheet" href="../../assets/pv-profile.css">',
        '<link rel="stylesheet" href="../../assets/author_profile.css">',
        '<link rel="stylesheet" href="../../assets/author_works_table.css">',
        f'<script type="application/ld+json">{_json_ld(schema)}</script>',
        "</head>",
        '<body class="seo-profile">',
        f'<header class="wrap"><p><a href="{esc(base)}/">Plastiverse Live</a></p></header>',
        '<main class="wrap">',
        '<div id="author-static-content">',
        f"<h1>{esc(name)}</h1>",
    ]
    if affiliations:
        parts.append(f"<p>{esc(', '.join(affiliations))}</p>")
    parts.extend(
        [
            f"<p>{esc(summary)}.</p>",
            '<p><a href="#author-profile-root">Jump to the interactive profile</a></p>',
        ]
    )
    if topics:
        parts.append(f"<h2>Topics</h2><p>{esc(', '.join(topics))}</p>")

    items = []
    for work in profile["works"]:
        if work["id"] in suppressed_works:
            continue
        year = f" ({esc(work['year'])})" if work.get("year") else ""
        doi = _doi_url(work.get("doi"))
        link = f' <a href="{esc(doi)}">DOI</a>' if doi else ""
        items.append(f"<li>{esc(work['title'])}{year}{link}</li>")
    if items:
        parts.append("<h2>Selected works</h2><ul>" + "".join(items) + "</ul>")
    identifiers = f'<a href="{openalex}">OpenAlex</a>'
    if orcid:
        identifiers += f' · <a href="{esc(orcid)}">ORCID</a>'
    parts.extend(
        [
            f"<p>{identifiers}</p>",
            f'<p class="muted">{DISCLAIMER}</p>',
            "</div>",
            '<p data-author-profile-back hidden><a href=""></a></p>',
            f'<div id="author-profile-root" data-author-profile data-author-id="{esc(aid)}" '
            'data-works-table="../../assets/author_works_table.js"></div>',
            '<script type="module" src="../../assets/author_page.js"></script>',
            "</main>",
            "</body></html>",
        ]
    )
    return "\n".join(parts) + "\n"


def write_author_sitemaps(site: Path, urls: list[str]) -> tuple[list[str], int]:
    filenames = []
    size = 0
    for number, start in enumerate(range(0, len(urls), URLS_PER_SITEMAP), 1):
        filename = f"sitemap-authors-{number}.xml"
        entries = [(url, None) for url in urls[start : start + URLS_PER_SITEMAP]]
        size += _write(site / filename, _urlset(entries))
        filenames.append(filename)
    return filenames, size


def fetch_object(key: str) -> bytes:
    # Cloudflare refuses the default Python-urllib agent (HTTP 403); name the client.
    request = Request(f"{R2_BASE_URL}{key}", headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=8) as response:
        data = response.read(MAX_OBJECT_BYTES + 1)
    if len(data) > MAX_OBJECT_BYTES:
        raise ValueError(f"oversized GX-5 object: {key}")
    return data


def _read_profiles(
    fetch: Callable[[str], bytes], suppressed: frozenset[str]
) -> tuple[list[dict[str, Any]], int]:
    raw = fetch("manifest.json")
    manifest = parse_manifest(raw)
    index = json.loads(raw)
    if index.get("seo_schema") != INDEX_SCHEMA:
        raise ValueError("missing GX-5 manifest schema")
    ids = index["ranked_ids"]
    if not isinstance(ids, list) or len(ids) != manifest.author_count:
        raise ValueError("invalid GX-5 ranked author list")
    for aid in ids:
        author_path(aid)
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate author in GX-5 index")
    bundle_count = max(1, (len(ids) + PROFILES_PER_BUNDLE - 1) // PROFILES_PER_BUNDLE)
    if manifest.shard_count != bundle_count:
        raise ValueError("invalid GX-5 bundle count")

    profiles = []
    reads = 1
    for start in range(0, len(ids), PROFILES_PER_BUNDLE):
        expected = ids[start : start + PROFILES_PER_BUNDLE]
        if all(aid in suppressed for aid in expected):
            continue
        key = bundle_key(start // PROFILES_PER_BUNDLE)
        bundle = json.loads(checked_object(fetch, manifest, key))
        reads += 1
        if (
            bundle["schema"] != BUNDLE_SCHEMA
            or [p["author_id"] for p in bundle["profiles"]] != expected
        ):
            raise ValueError(f"invalid GX-5 bundle: {key}")
        profiles.extend(p for p in bundle["profiles"] if p["author_id"] not in suppressed)
    return profiles, reads


def build_global_site(
    site: Path,
    suppressions: Path,
    *,
    base_url: str = DEFAULT_BASE_URL,
    fetch: Callable[[str], bytes] = fetch_object,
) -> dict[str, int] | None:
    """Stage all pages before publishing them. A failed fetch clears prior GX-5 output."""
    base = _normalise_base(base_url)
    site = site.resolve()
    site.mkdir(parents=True, exist_ok=True)
    authors = site / AUTHOR_DIR
    if authors.resolve() != authors or (
        authors.exists() and not (authors / OUTPUT_MARKER).is_file()
    ):
        raise ValueError(f"GX-5 output would replace an existing route: {authors}")
    suppressed_authors, suppressed_works = load_suppressions(suppressions)

    with TemporaryDirectory(dir=site, prefix=".gx5-") as directory:
        stage = Path(directory)
        try:
            profiles, reads = _read_profiles(fetch, suppressed_authors)
        except (OSError, HTTPException, PublishError, ValueError, KeyError, TypeError) as exc:
            LOG.warning("Global author SEO pages skipped: %s", exc)
            profiles, reads = [], 0

        urls = []
        size = 0
        for profile in profiles:
            route = author_path(profile["author_id"])
            page = render_page(profile, base, suppressed_works)
            size += _write(stage / route.strip("/") / "index.html", page)
            urls.append(f"{base}{route}")
        filenames, sitemap_size = write_author_sitemaps(stage, urls)
        index = global_sitemap_index(site, filenames, base)
        if index is not None:
            _write(stage / "sitemap.xml", index)
        if urls:
            (stage / AUTHOR_DIR / OUTPUT_MARKER).touch()

        if authors.exists():
            shutil.rmtree(authors)
        if urls:
            (stage / AUTHOR_DIR).replace(authors)
        for filename in filenames:
            (stage / filename).replace(site / filename)
        if index is not None:
            (stage / "sitemap.xml").replace(site / "sitemap.xml")
        for path in site.glob("sitemap-authors-*.xml"):
            if re.fullmatch(r"sitemap-authors-\d+\.xml", path.name) and path.name not in filenames:
                path.unlink()
        if reads:
            reconcile_global_author_pages(
                site, {profile["author_id"] for profile in profiles}, base
            )

    return {"pages": len(urls), "bytes": size + sitemap_size, "reads": reads} if reads else None
