"""Build GX-3 profile and name-search shards from the local global partition."""

from __future__ import annotations

import json
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from atlas.build.expert_metrics import primary_affiliations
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
from atlas.ingest.global_raw import _atomic_write_bytes

DEFAULT_SHARD_COUNT = 4096
MANIFEST_SCHEMA = "gx3-author-manifest-v1"
SHARD_SCHEMA = "gx3-author-shard-v1"
MIN_WORKS = 3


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
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Write all author shards and the populated search shards, then their manifest."""
    if not 1 <= shard_count <= DEFAULT_SHARD_COUNT:
        raise ValueError(f"shard count must be between 1 and {DEFAULT_SHARD_COUNT}")
    records = {}
    for record in pq.read_table(records_path).to_pylist():
        if record["works_count"] >= MIN_WORKS:
            aid = record["author_id"]
            if not aid or aid in records:
                raise ValueError("missing or duplicate author ID in author records")
            records[aid] = record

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
        by_shard[author_shard_key(aid, shard_count)].append(author)
        for prefix in search_prefixes(record["name"] or ""):
            search[prefix].append([aid, name, len(work_ids), top_country])

    objects = {}
    for index in range(shard_count):
        shard = f"{index:03x}"
        key = f"authors/{shard[:2]}/{shard}.json"
        payloads = _author_files(
            by_shard[key], full_work, rows_by_work, work_authors, institution_names
        )
        for aid, payload in payloads.items():
            record = records[aid]
            payload["author"] = {
                **{k: v for k, v in payload["author"].items() if v is not None},
                "countries": record["countries"] or [],
                "top_topics": record["top_topics"] or [],
            }
            # The region helper keeps even an unknown year. GX-3 omits all null work fields.
            payload["works"] = [
                {key: value for key, value in work.items() if value is not None}
                for work in payload["works"]
            ]
        data = encode({"schema": SHARD_SCHEMA, "authors": payloads})
        _atomic_write_bytes(out_dir / key, data)
        objects[key] = {"sha256": sha256(data).hexdigest(), "bytes": len(data)}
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
