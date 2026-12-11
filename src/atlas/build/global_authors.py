"""Build GX-3 profile and name-search shards from the local global partition."""

from __future__ import annotations

import json
import unicodedata
import urllib.parse
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from atlas.build.curation import load_suppressions
from atlas.build.expert_metrics import citations_by_year, primary_affiliations
from atlas.build.global_seo import (
    AUTHOR_ID,
    BUNDLE_SCHEMA,
    INDEX_SCHEMA,
    MAX_OBJECT_BYTES,
    PROFILES_PER_BUNDLE,
    bundle_key,
    checked_object,
    project_profile,
)
from atlas.build.region_export import (
    AUTHOR_FILE_KEYS,
    AUTHORSHIP_COLUMNS,
    DEFAULT_CONFIG_DIR,
    RawWorkFields,
    _author_files,
    _load_yaml,
    _ordered,
    _sorted_union,
    _text,
    _work_tags,
    encode,
    read_raw_fields,
    read_work_countries,
)
from atlas.ingest.contact_scrub import EMAIL_RE, redact_contacts
from atlas.ingest.global_raw import _atomic_write_bytes
from atlas.ingest.wikidata_photos import classify_license, is_usable
from atlas.publish.r2 import parse_manifest

DEFAULT_SHARD_COUNT = 4096
MANIFEST_SCHEMA = "gx3-author-manifest-v1"
SHARD_SCHEMA = "gx3-author-shard-v1"
MIN_WORKS = 3


def _scrub_enrichment(value: Any) -> Any:
    if isinstance(value, str):
        return redact_contacts(value)
    if isinstance(value, list):
        return [_scrub_enrichment(item) for item in value]
    if isinstance(value, dict):
        return {key: _scrub_enrichment(item) for key, item in value.items()}
    return value


def _https_url(value: Any) -> bool:
    try:
        # A scrubbed URL can hold "[email removed]", which urlparse reads as a broken IPv6 host.
        parsed = urllib.parse.urlparse(str(value or ""))
        parsed.port  # noqa: B018 - raises ValueError on a malformed host or port
    except ValueError:
        return False
    decoded = urllib.parse.unquote(str(value or ""))
    return parsed.scheme == "https" and bool(parsed.netloc) and redact_contacts(decoded) == decoded


def _assert_no_email(value: Any, author_id: str, path: str = "") -> None:
    if isinstance(value, str) and EMAIL_RE.search(value):
        raise ValueError(f"{author_id} {path}: literal email in shard")
    if isinstance(value, list):
        for index, item in enumerate(value):
            _assert_no_email(item, author_id, f"{path}[{index}]")
    if isinstance(value, dict):
        for key, item in value.items():
            _assert_no_email(item, author_id, f"{path}.{key}" if path else key)


def _scrub_shard_text(value: Any) -> tuple[Any, int]:
    """Remove literal email addresses from free-text values before the final shard guard."""
    if isinstance(value, str):
        matches = list(EMAIL_RE.finditer(value))
        return EMAIL_RE.sub("[email removed]", value), len(matches)
    if isinstance(value, list):
        cleaned = []
        count = 0
        for item in value:
            scrubbed, item_count = _scrub_shard_text(item)
            cleaned.append(scrubbed)
            count += item_count
        return cleaned, count
    if isinstance(value, dict):
        cleaned = {}
        count = 0
        for key, item in value.items():
            scrubbed, item_count = _scrub_shard_text(item)
            cleaned[key] = scrubbed
            count += item_count
        return cleaned, count
    return value, 0


def _rows(path: Path, columns: Sequence[str]) -> Iterator[dict[str, Any]]:
    with pq.ParquetFile(path) as table:
        for batch in table.iter_batches(columns=list(columns)):
            yield from batch.to_pylist()


def author_shard_key(author_id: str, shard_count: int = DEFAULT_SHARD_COUNT) -> str:
    """Use the first three SHA-256 hex digits, reduced modulo the configured shard count."""
    prefix = sha256(author_id.encode("utf-8")).hexdigest()[:3]
    shard = f"{int(prefix, 16) % shard_count:03x}"
    return f"authors/{shard[:2]}/{shard}.json"


def _name_prefix(name: str) -> str:
    folded = unicodedata.normalize("NFKD", name).casefold()
    return "".join(letter for letter in folded if letter.isalpha())[:2]


def search_prefixes(name: str) -> set[str]:
    """Index the display name and a family-name estimate, preserving non-Latin letters."""
    before_comma, comma, _ = name.partition(",")
    words = name.split()
    family = before_comma if comma else words[-1] if words else ""
    return {_name_prefix(name), _name_prefix(family)} - {""} or {"_"}


def _profile_works(
    partition: Path,
    rows_by_work: dict[str, list[dict[str, Any]]],
    raw_dir: Path | None,
) -> tuple[dict[str, dict[str, Any]], dict[str, list[tuple[str | None, str]]]]:
    full_work = {}
    work_authors = {}
    raw = read_raw_fields(raw_dir, rows_by_work.keys()) if raw_dir and rows_by_work else {}
    query = _load_yaml(DEFAULT_CONFIG_DIR / "queries.yml")
    taxonomy = _load_yaml(DEFAULT_CONFIG_DIR / "taxonomy.yml")
    columns = (
        "work_id",
        "title",
        "publication_year",
        "cited_by_count",
        "doi",
        "primary_topic_name",
    )
    for base in _rows(partition / "works.parquet", columns):
        wid = base["work_id"]
        if wid not in rows_by_work:
            continue
        authors = {}
        institutions = set()
        # The region ordering uses author position. Break ties by name for shuffled inputs.
        for row in _ordered(sorted(rows_by_work[wid], key=lambda r: r["author_name"] or "")):
            aid = _text(row["author_id"])
            name = _text(row["author_name"]) or ""
            authors.setdefault(aid or f"name:{name}", (aid, name))
            if row["institution_id"]:
                institutions.add(row["institution_id"])
        work_authors[wid] = list(authors.values())
        title = _text(base["title"]) or ""
        source = raw.get(wid) or RawWorkFields(primary_topic_name=base["primary_topic_name"] or "")
        domains, facets = _work_tags(title, source.abstract, source, query, taxonomy)
        full_work[wid] = {
            "author_ids": [aid for aid, _ in work_authors[wid] if aid],
            "cited_by_count": base["cited_by_count"],
            "doi": _text(base["doi"]),
            "domain_tags": domains,
            "facet_tags": facets,
            "institution_ids": sorted(institutions),
            "journal": source.journal,
            "oa_url": source.oa_url,
            "title": title,
            "work_id": wid,
            "year": base["publication_year"],
        }
    if full_work.keys() != rows_by_work.keys():
        raise ValueError("global authorships reference missing works")
    return full_work, work_authors


def build_author_shards(
    partition: Path,
    records_path: Path,
    out_dir: Path,
    *,
    shard_count: int = DEFAULT_SHARD_COUNT,
    raw_dir: Path | None = None,
    enrichment_path: Path | None = None,
    suppressions_path: Path | None = None,
    fallback: bool = False,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Write GX-3 author/search shards or profile-only shards for thin fallback authors."""
    if not 1 <= shard_count <= DEFAULT_SHARD_COUNT:
        raise ValueError(f"shard count must be between 1 and {DEFAULT_SHARD_COUNT}")
    suppressed_authors = (
        load_suppressions(suppressions_path)[0] if suppressions_path else frozenset()
    )
    records = {}
    for record in pq.read_table(records_path).to_pylist():
        eligible = (
            1 <= record["works_count"] < MIN_WORKS
            if fallback
            else record["works_count"] >= MIN_WORKS
        )
        if eligible and record["author_id"] not in suppressed_authors:
            aid = record["author_id"]
            if not aid or aid in records:
                raise ValueError("missing or duplicate author ID in author records")
            records[aid] = record

    if fallback and not records:
        raise ValueError("fallback needs records built with --min-works 1")

    enrichment: dict[str, dict[str, Any]] = {}
    if enrichment_path is not None and enrichment_path.exists():
        loaded = json.loads(enrichment_path.read_text(encoding="utf-8"))
        enrichment = loaded.get("authors", loaded)

    works_by_author = defaultdict(set)
    authorships_path = partition / "authorships.parquet"
    for row in _rows(authorships_path, ("author_id", "work_id")):
        if row["author_id"] in records:
            works_by_author[row["author_id"]].add(row["work_id"])
    if any(len(works_by_author[aid]) != row["works_count"] for aid, row in records.items()):
        raise ValueError("author records and global authorships disagree on work counts")

    rows_by_work = {wid: [] for ids in works_by_author.values() for wid in ids}
    institutions_by_author = defaultdict(set)
    orcids_by_author = defaultdict(set)
    for row in _rows(authorships_path, AUTHORSHIP_COLUMNS):
        if row["work_id"] in rows_by_work:
            rows_by_work[row["work_id"]].append(row)
        aid = row["author_id"]
        if aid in records:
            if row["institution_id"]:
                institutions_by_author[aid].add(row["institution_id"])
            if row["author_orcid"]:
                orcids_by_author[aid].add(row["author_orcid"])

    full_work, work_authors = _profile_works(partition, rows_by_work, raw_dir)
    institution_names = {
        row["institution_id"]: row["display_name"] or row["institution_id"]
        for row in _rows(partition / "institutions.parquet", ("institution_id", "display_name"))
    }
    work_countries = read_work_countries(
        _rows(partition / "work_regions.parquet", ("work_id", "region_kind", "region_code"))
    )
    by_shard = defaultdict(list)
    search = defaultdict(list)
    scrubbed_email_count = 0
    for aid, record in sorted(records.items()):
        work_ids = sorted(works_by_author[aid])
        name = record["name"] or aid
        countries = record["countries"] or []
        counts = Counter(code for wid in work_ids for code in work_countries.get(wid, ()))
        top_country = min(countries, key=lambda code: (-counts[code], code), default=None)
        author = dict.fromkeys(AUTHOR_FILE_KEYS - {"affiliation_history", "citations_by_year"})
        author.update(
            author_id=aid,
            cited_by_count=record["cited_by_count"],
            domain_tags=_sorted_union(full_work[wid]["domain_tags"] for wid in work_ids),
            first_year=record["first_year"],
            h_index=record["h_index"],
            institution_ids=sorted(institutions_by_author[aid]),
            last_year=record["last_year"],
            name=name,
            orcid=min(orcids_by_author[aid], default=None),
            plastic_basis="atlas_corpus",
            plastic_citations=record["citations_sum"],
            plastic_works_count=len(work_ids),
            primary_affiliations=primary_affiliations(
                {}, record["last_institution_ids"] or [], institution_names
            ),
            work_count=len(work_ids),
            work_ids=work_ids,
        )
        counts_by_year = record.get("counts_by_year") or []
        citations = (
            {
                entry["year"]: entry["cited_by_count"]
                for entry in counts_by_year
                if isinstance(entry, Mapping)
                and isinstance(entry.get("year"), int)
                and not isinstance(entry.get("year"), bool)
                and isinstance(entry.get("cited_by_count"), int)
                and not isinstance(entry.get("cited_by_count"), bool)
                and entry["cited_by_count"] >= 0
            }
            if isinstance(counts_by_year, list)
            else {}
        )
        first_year = record.get("first_year")
        if not isinstance(first_year, int) or isinstance(first_year, bool):
            first_year = None
        author["citations_by_year"] = citations_by_year(
            {
                "cites_by_year": citations,
                "plastic_by_year": None,
                "first_pub_year": first_year,
            },
            datetime.now(UTC).year,
        )
        by_shard[author_shard_key(aid, shard_count)].append(author)
        if not fallback:
            for prefix in search_prefixes(record["name"] or ""):
                search[prefix].append([aid, name, len(work_ids), top_country])

    objects = {}
    for index in range(shard_count):
        shard = f"{index:03x}"
        key = f"authors/{shard[:2]}/{shard}.json"
        payloads = _author_files(
            by_shard[key],
            full_work,
            rows_by_work,
            work_authors,
            institution_names,
            author_metrics={
                author["author_id"]: records[author["author_id"]] for author in by_shard[key]
            },
        )
        for aid, payload in payloads.items():
            record = records[aid]
            payload["author"] = {
                **{k: v for k, v in payload["author"].items() if v is not None},
                "countries": record["countries"] or [],
                "top_topics": record["top_topics"] or [],
            }
            if fallback:
                payload["author"]["thin"] = True
            extra = enrichment.get(aid, {})
            for enrichment_key in ("profile", "photo", "datasets", "funders"):
                value = _scrub_enrichment(extra.get(enrichment_key))
                if enrichment_key == "profile" and isinstance(value, dict):
                    value["links"] = [
                        link
                        for link in value.get("links", [])
                        if isinstance(link, dict)
                        and _https_url(link.get("url"))
                        and str(link.get("label") or "").strip()
                    ]
                if enrichment_key == "photo" and isinstance(value, dict):
                    licence = classify_license(value.get("licence"))
                    if not is_usable(
                        licence, True, value.get("url"), value.get("source"), value.get("credit")
                    ):
                        continue
                if value:
                    payload["author"][enrichment_key] = value
            # The region helper keeps even an unknown year. GX-3 omits all null work fields.
            payload["works"] = [
                {key: value for key, value in work.items() if value is not None}
                for work in payload["works"]
            ]
            payload, scrubbed_count = _scrub_shard_text(payload)
            payloads[aid] = payload
            scrubbed_email_count += scrubbed_count
            _assert_no_email(payload, aid)
        data = encode({"schema": SHARD_SCHEMA, "authors": payloads})
        _atomic_write_bytes(out_dir / key, data)
        objects[key] = {"sha256": sha256(data).hexdigest(), "bytes": len(data)}
    if scrubbed_email_count:
        print(f"scrubbed {scrubbed_email_count} email(s) from work text")
    if not fallback:
        for prefix, entries in sorted(search.items()):
            key = f"search/{prefix}.json"
            entries.sort(key=lambda entry: (entry[1].casefold(), entry[0]))
            data = encode({"entries": entries})
            _atomic_write_bytes(out_dir / key, data)
            objects[key] = {"sha256": sha256(data).hexdigest(), "bytes": len(data)}

    manifest = {
        "schema": MANIFEST_SCHEMA,
        "shard_count": shard_count,
        "author_count": len(records),
        "objects": objects,
    }
    manifest_path = out_dir / "manifest.json"
    if generated_at is None:
        try:
            previous = json.loads(manifest_path.read_bytes())
            timestamp = previous.pop("generated_at")
            if previous == manifest and isinstance(timestamp, str):
                generated_at = timestamp
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    manifest["generated_at"] = generated_at or datetime.now(UTC).isoformat(timespec="seconds")
    _atomic_write_bytes(manifest_path, encode(manifest))
    return manifest


def rank_seo_authors(
    records: Iterable[dict[str, Any]],
    suppressed: frozenset[str],
) -> list[str]:
    """Sort by corpus works, career citations, latest corpus year and compact author ID."""
    eligible = [
        row
        for row in records
        if row["works_count"] >= MIN_WORKS
        and row["author_id"] not in suppressed
        and AUTHOR_ID.fullmatch(row["author_id"] or "")
    ]
    eligible.sort(
        key=lambda row: (
            -row["works_count"],
            -(row["cited_by_count"] or 0),
            -(row["last_year"] or 0),
            row["author_id"],
        )
    )
    ranked = []
    seen = set()
    for row in eligible:
        aid = row["author_id"]
        if aid not in seen:
            seen.add(aid)
            ranked.append(aid)
    return ranked


def build_seo_bundles(
    records_path: Path,
    shard_dir: Path,
    out_dir: Path,
    suppressions: Path,
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Create a ranked manifest and browser-independent SEO bundles from local GX-3 shards."""
    if shard_dir.resolve() == out_dir.resolve():
        raise ValueError("GX-5 and GX-3 require separate output directories")
    source = parse_manifest((shard_dir / "manifest.json").read_bytes())
    suppressed_authors, suppressed_works = load_suppressions(suppressions)
    columns = ("author_id", "works_count", "cited_by_count", "last_year")
    ids = rank_seo_authors(_rows(records_path, columns), suppressed_authors)
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate author ID in SEO selection")

    by_shard = defaultdict(list)
    for aid in ids:
        by_shard[author_shard_key(aid, source.shard_count)].append(aid)

    def read_object(key: str) -> bytes:
        return (shard_dir / key).read_bytes()

    profiles = {}
    for key, selected in sorted(by_shard.items()):
        shard = json.loads(checked_object(read_object, source, key))
        if shard["schema"] != SHARD_SCHEMA:
            raise ValueError(f"unexpected GX-3 author shard schema: {key}")
        for aid in selected:
            payload = shard["authors"].get(aid)
            if not payload or payload["author"]["author_id"] != aid:
                raise ValueError(
                    f"{aid} missing from {key}; rebuild GX-3 shards from these records"
                )
            profiles[aid] = project_profile(payload, suppressed_works)

    objects = {}
    for start in range(0, max(1, len(ids)), PROFILES_PER_BUNDLE):
        key = bundle_key(start // PROFILES_PER_BUNDLE)
        batch = [profiles[aid] for aid in ids[start : start + PROFILES_PER_BUNDLE]]
        data = encode({"schema": BUNDLE_SCHEMA, "profiles": batch})
        if len(data) > MAX_OBJECT_BYTES:
            raise ValueError(f"oversized GX-5 bundle: {key}")
        _atomic_write_bytes(out_dir / key, data)
        objects[key] = {"sha256": sha256(data).hexdigest(), "bytes": len(data)}
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "seo_schema": INDEX_SCHEMA,
        "shard_count": len(objects),
        "author_count": len(ids),
        "ranked_ids": ids,
        "objects": objects,
        "generated_at": generated_at or datetime.now(UTC).isoformat(timespec="seconds"),
    }
    _atomic_write_bytes(out_dir / "manifest.json", encode(manifest))
    return manifest
