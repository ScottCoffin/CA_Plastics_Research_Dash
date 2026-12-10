"""Local partition of the PLAT-4a global raw store (PLAT-4b slice 1, unpublished).

Reads the gzip JSONL pages written by ``atlas.ingest.global_raw`` (line 1 a ``page_header``,
then one unmodified OpenAlex work per line) and writes two ignored Parquet tables:

- ``works.parquet``: one row per OpenAlex work (latest page wins), every row labelled
  ``screening_status = "unscreened_query_hit"``, with ``pmid`` compacted from ``ids.pmid``.
- ``work_regions.parquet``: one row per (work, region). Region kinds are ``country``
  (ISO alpha-2), ``subdivision`` (ISO ``CC-SUB`` form, only when the record carries a
  subdivision code) and ``registry_region`` (slug of each registry region whose predicate
  matches). Assigning a work to every region it touches is a local join; nothing is fetched.
  A registry region also matches when an authorship institution id is in the region's
  institution registry (``registry_institution``, PLAT-4b slice 2).

PLAT-4 slice 4 adds two more tables from the same winning record of each work:

- ``authorships.parquet``: one row per (work, author position, institution); an authorship
  with no institution gets one row with null institution fields. Author names and institutions
  are published for the global graph; emails are redacted from raw affiliations.
- ``institutions.parquet``: one row per institution id seen in authorships, with distinct work
  and author counts and the first and last publication year of its works.

Region names are never written here: predicates come from ``regions/_registry.yml`` through
``atlas.regions.scope``. The strict raw-affiliation rule for the default region is the
engine's existing ``normalize.matches_california_affiliation``, because no scope helper can
express it (see ``docs/api_notes/global_partition.md``).
"""

from __future__ import annotations

import gzip
import json
import os
import re
import tempfile
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from atlas.ingest.global_delta import active_work, load_tombstones, tombstone_path_for
from atlas.ingest.normalize import matches_california_affiliation, redact_emails
from atlas.regions import scope
from atlas.regions.registry import Region, load_registry

DEFAULT_RAW_DIR = Path("data/raw/openalex_global")
DEFAULT_OUT_DIR = Path("data/processed/global")
WORKS_FILE = "works.parquet"
WORK_REGIONS_FILE = "work_regions.parquet"
AUTHORSHIPS_FILE = "authorships.parquet"
INSTITUTIONS_FILE = "institutions.parquet"
WORK_RAW_FIELDS_FILE = "work_raw_fields.parquet"
WORK_FUNDERS_FILE = "work_funders.parquet"
# Rows are collected per batch so the authorship table never sits in Python memory whole.
AUTHORSHIP_FLUSH_ROWS = 100_000

SCREENING_UNSCREENED = "unscreened_query_hit"
REGION_KINDS = ("country", "subdivision", "registry_region")
BASES = (
    "institution_country",
    "author_country",
    "raw_affiliation",
    "registry_predicate",
    "registry_institution",
)
# Strongest evidence first; the first basis that applies to a (work, region) pair wins.
BASIS_PREFERENCE = (
    "institution_country",
    "registry_institution",
    "registry_predicate",
    "author_country",
    "raw_affiliation",
)
OPENALEX_PREFIX = "https://openalex.org/"

WORKS_SCHEMA = pa.schema(
    [
        ("work_id", pa.string()),
        ("doi", pa.string()),
        ("pmid", pa.string()),
        ("title", pa.string()),
        ("publication_year", pa.int32()),
        ("publication_date", pa.string()),
        ("type", pa.string()),
        ("language", pa.string()),
        ("primary_topic_id", pa.string()),
        ("primary_topic_name", pa.string()),
        ("primary_topic_field", pa.string()),
        ("is_retracted", pa.bool_()),
        ("cited_by_count", pa.int64()),
        ("screening_status", pa.string()),
        ("query_version", pa.string()),
        ("query_hash", pa.string()),
    ]
)
WORK_REGIONS_SCHEMA = pa.schema(
    [
        ("work_id", pa.string()),
        ("region_kind", pa.string()),
        ("region_code", pa.string()),
        ("basis", pa.string()),
    ]
)

AUTHORSHIPS_SCHEMA = pa.schema(
    [
        ("work_id", pa.string()),
        ("author_position", pa.int32()),
        ("author_id", pa.string()),
        ("author_name", pa.string()),
        ("author_orcid", pa.string()),
        ("is_corresponding", pa.bool_()),
        ("institution_id", pa.string()),
        ("institution_name", pa.string()),
        ("institution_ror", pa.string()),
        ("institution_country", pa.string()),
        ("institution_type", pa.string()),
        ("raw_affiliation", pa.string()),
        ("author_countries", pa.list_(pa.string())),
    ]
)
INSTITUTIONS_SCHEMA = pa.schema(
    [
        ("institution_id", pa.string()),
        ("display_name", pa.string()),
        ("ror", pa.string()),
        ("country_code", pa.string()),
        ("type", pa.string()),
        ("works_n", pa.int64()),
        ("authors_n", pa.int64()),
        ("first_year", pa.int32()),
        ("last_year", pa.int32()),
    ]
)
WORK_RAW_FIELDS_SCHEMA = pa.schema(
    [
        pa.field("work_id", pa.string(), nullable=False),
        pa.field("abstract", pa.string()),
        pa.field("topic_names", pa.list_(pa.string())),
        pa.field("primary_topic_name", pa.string()),
        pa.field("journal", pa.string()),
        pa.field("is_oa", pa.bool_()),
        pa.field("oa_url", pa.string()),
        pa.field("first_seen", pa.string()),
        pa.field(
            "cited_by_year",
            pa.list_(pa.struct([("year", pa.int32()), ("count", pa.int32())])),
        ),
    ]
)
_LEGACY_WORK_RAW_FIELDS_SCHEMA = pa.schema(list(WORK_RAW_FIELDS_SCHEMA)[:-1])
WORK_FUNDERS_SCHEMA = pa.schema(
    [
        pa.field("work_id", pa.string(), nullable=False),
        pa.field("funder_id", pa.string(), nullable=False),
        pa.field("funder_name", pa.string()),
        pa.field("award_ids", pa.list_(pa.string())),
    ]
)

_PMID_TAIL = re.compile(r"(\d+)$")
_RAW_BOUNDARY = r"(?<![A-Za-z]){}(?![A-Za-z])"


class NoRawStoreError(RuntimeError):
    """The raw pages directory is absent or holds no page files."""


@dataclass(frozen=True)
class PartitionResult:
    works: int
    work_regions: int
    skipped_records: int
    works_path: Path
    work_regions_path: Path
    authorships: int = 0
    institutions: int = 0
    authorships_path: Path | None = None
    institutions_path: Path | None = None
    work_raw_fields_path: Path | None = None
    work_funders_path: Path | None = None


def raw_page_paths(raw_dir: str | Path) -> list[Path]:
    """Page files in ``<raw_dir>/pages``, sorted by name (not the archived restart folders)."""
    pages = Path(raw_dir) / "pages"
    if not pages.is_dir():
        return []
    return sorted(pages.glob("*.jsonl.gz"))


def _read_header(path: Path) -> dict[str, Any]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        first = handle.readline()
    header = json.loads(first)
    if not isinstance(header, dict) or header.get("record_type") != "page_header":
        raise ValueError(f"{path}: first line is not a page_header record")
    return header


def _read_works(
    path: Path, tombstones: Mapping[str, Mapping[str, Any]] | None = None
) -> Iterable[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        handle.readline()
        for line in handle:
            if line.strip():
                work = json.loads(line)
                if tombstones is not None:
                    active = active_work(work, tombstones)
                    if active is None:
                        continue
                    work = active
                yield work


def _short_id(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.startswith(OPENALEX_PREFIX):
        text = text[len(OPENALEX_PREFIX) :]
    return text or None


def compact_pmid(value: object) -> str | None:
    """``"https://pubmed.ncbi.nlm.nih.gov/123"`` -> ``"123"``; anything without digits -> None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return str(value) if value > 0 else None
    if not isinstance(value, str):
        return None
    match = _PMID_TAIL.search(value.strip().rstrip("/"))
    return match.group(1) if match else None


def _country(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    code = value.strip().upper()
    return code if len(code) == 2 and code.isalpha() else None


def _text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def work_row(work: Mapping[str, Any], header: Mapping[str, Any]) -> dict[str, Any] | None:
    """One ``works.parquet`` row, or None when the record has no OpenAlex id."""
    work_id = _short_id(work.get("id"))
    if work_id is None:
        return None
    ids = work.get("ids") or {}
    primary_topic = work.get("primary_topic") or {}
    year = work.get("publication_year")
    cited = work.get("cited_by_count")
    return {
        "work_id": work_id,
        "doi": _text(work.get("doi")) or _text(ids.get("doi")),
        "pmid": compact_pmid(ids.get("pmid")),
        "title": _text(work.get("title")) or _text(work.get("display_name")),
        "publication_year": int(year) if isinstance(year, int) else None,
        "publication_date": _text(work.get("publication_date")),
        "type": _text(work.get("type")),
        "language": _text(work.get("language")),
        "primary_topic_id": _short_id(primary_topic.get("id")),
        "primary_topic_name": _text(primary_topic.get("display_name")),
        "primary_topic_field": _text((primary_topic.get("field") or {}).get("display_name")),
        "is_retracted": bool(work.get("is_retracted")),
        "cited_by_count": int(cited) if isinstance(cited, int) else None,
        "screening_status": SCREENING_UNSCREENED,
        "query_version": str(header.get("query_version") or ""),
        "query_hash": str(header.get("query_hash") or ""),
    }


def _raw_affiliation_strings(authorship: Mapping[str, Any]) -> list[str]:
    values = list(authorship.get("raw_affiliation_strings") or [])
    for affiliation in authorship.get("affiliations") or []:
        if isinstance(affiliation, Mapping):
            values.append(affiliation.get("raw_affiliation_string"))
    return [value for value in values if isinstance(value, str) and value.strip()]


def _unique(values: Iterable[str | None]) -> list[str]:
    seen: dict[str, None] = {}
    for value in values:
        if value:
            seen.setdefault(value, None)
    return list(seen)


def authorship_rows(work: Mapping[str, Any]) -> list[dict[str, Any]]:
    """``authorships.parquet`` rows for one work; position is the 0-based index in the list."""
    work_id = _short_id(work.get("id"))
    if work_id is None:
        return []
    rows: list[dict[str, Any]] = []
    for position, authorship in enumerate(work.get("authorships") or []):
        if not isinstance(authorship, Mapping):
            continue
        author = authorship.get("author") or {}
        raw = _raw_affiliation_strings(authorship)
        corresponding = authorship.get("is_corresponding")
        base = {
            "work_id": work_id,
            "author_position": position,
            "author_id": _short_id(author.get("id")),
            "author_name": _text(author.get("display_name")),
            "author_orcid": _text(author.get("orcid")),
            "is_corresponding": corresponding if isinstance(corresponding, bool) else None,
            "raw_affiliation": redact_emails(raw[0]) if raw else None,
            "author_countries": _unique(_country(c) for c in authorship.get("countries") or []),
        }
        institutions = [i for i in authorship.get("institutions") or [] if isinstance(i, Mapping)]
        if not institutions:
            rows.append(_institution_fields(base, None))
        for institution in institutions:
            rows.append(_institution_fields(base, institution))
    return rows


def _institution_fields(base: Mapping[str, Any], institution: Mapping[str, Any] | None) -> dict:
    if institution is None:
        fields: dict[str, Any] = {}
    else:
        fields = {
            "institution_id": _short_id(institution.get("id")),
            "institution_name": _text(institution.get("display_name")),
            "institution_ror": _text(institution.get("ror")),
            "institution_country": _country(institution.get("country_code")),
            "institution_type": _text(institution.get("type")),
        }
    empty = {
        "institution_id": None,
        "institution_name": None,
        "institution_ror": None,
        "institution_country": None,
        "institution_type": None,
    }
    row = {**base, **empty, **fields}
    if row["institution_name"]:
        row["institution_name"] = redact_emails(row["institution_name"])
    if row["author_name"]:
        row["author_name"] = redact_emails(row["author_name"])
    return row


def institutions_table(authorships: pa.Table, works: pa.Table) -> pa.Table:
    """One row per institution id: distinct works and authors, first and last year of its works."""
    years = works.select(["work_id", "publication_year"])
    with_inst = authorships.filter(pc.is_valid(authorships.column("institution_id")))
    # List columns cannot ride through a join; keep only the scalar fields the aggregate reads.
    slim = with_inst.select(
        [
            "work_id",
            "author_id",
            "institution_id",
            "institution_name",
            "institution_ror",
            "institution_country",
            "institution_type",
        ]
    )
    joined = slim.join(years, keys="work_id", join_type="left outer")
    agg = joined.group_by("institution_id").aggregate(
        [
            ("work_id", "count_distinct"),
            ("author_id", "count_distinct"),
            ("institution_name", "min"),
            ("institution_ror", "min"),
            ("institution_country", "min"),
            ("institution_type", "min"),
            ("publication_year", "min"),
            ("publication_year", "max"),
        ]
    )
    table = pa.Table.from_arrays(
        [
            agg.column("institution_id"),
            agg.column("institution_name_min"),
            agg.column("institution_ror_min"),
            agg.column("institution_country_min"),
            agg.column("institution_type_min"),
            agg.column("work_id_count_distinct"),
            agg.column("author_id_count_distinct"),
            agg.column("publication_year_min"),
            agg.column("publication_year_max"),
        ],
        schema=INSTITUTIONS_SCHEMA,
    )
    return table.sort_by("institution_id")


def _raw_affiliation_hit(region: Region, text: str) -> bool:
    """Strict rule for the default region (mirrors normalize); word-bounded terms otherwise."""
    if region.slug == scope.DEFAULT_REGION_SLUG:
        return matches_california_affiliation(text)
    terms = region.predicate.raw_affiliation_terms if region.predicate else ()
    return any(re.search(_RAW_BOUNDARY.format(re.escape(t)), text, re.IGNORECASE) for t in terms)


def _institution_hit(region: Region, institution: Mapping[str, Any], country: str | None) -> bool:
    predicate = region.predicate
    if predicate is None:
        return False
    allowed = {"", *(code.upper() for code in predicate.country_codes)}
    if (country or "") not in allowed:
        return False
    geo = institution.get("geo") or {}
    region_name = _text(geo.get("region"))
    if region_name and region_name.casefold() in {
        name.casefold() for name in predicate.institution_region_names
    }:
        return True
    subdivision = _text(geo.get("country_subdivision_code"))
    return bool(subdivision) and subdivision.upper() in {
        code.upper() for code in predicate.ror_subdivision_codes
    }


def work_region_bases(
    work: Mapping[str, Any],
    regions: Sequence[Region],
    institution_ids: Mapping[str, frozenset[str]] | None = None,
) -> dict[tuple[str, str], str]:
    """``{(region_kind, region_code): basis}`` for one work; strongest basis per pair.

    ``institution_ids`` maps a region slug to its registry institution ids (loaded once per run).
    """
    found: dict[tuple[str, str], str] = {}

    def offer(kind: str, code: str, basis: str) -> None:
        current = found.get((kind, code))
        if current is None or BASIS_PREFERENCE.index(basis) < BASIS_PREFERENCE.index(current):
            found[(kind, code)] = basis

    authorships = [a for a in work.get("authorships") or [] if isinstance(a, Mapping)]
    institutions: list[tuple[Mapping[str, Any], str | None]] = []
    work_institution_ids: set[str] = set()
    for authorship in authorships:
        for institution in authorship.get("institutions") or []:
            if not isinstance(institution, Mapping):
                continue
            country = _country(institution.get("country_code"))
            institutions.append((institution, country))
            inst_id = _short_id(institution.get("id"))
            if inst_id:
                work_institution_ids.add(inst_id)
            if country:
                offer("country", country, "institution_country")
                geo = institution.get("geo") or {}
                subdivision = _text(geo.get("country_subdivision_code"))
                if subdivision:
                    code = subdivision.upper()
                    if "-" not in code:
                        code = f"{country}-{code}"
                    offer("subdivision", code, "institution_country")
        for code in authorship.get("countries") or []:
            country = _country(code)
            if country:
                offer("country", country, "author_country")

    raw_texts = [
        text for authorship in authorships for text in _raw_affiliation_strings(authorship)
    ]
    for region in regions:
        if region.predicate is None:
            continue
        registry_ids = (institution_ids or {}).get(region.slug, frozenset())
        if work_institution_ids & registry_ids:
            offer("registry_region", region.slug, "registry_institution")
        if any(_institution_hit(region, inst, country) for inst, country in institutions):
            offer("registry_region", region.slug, "registry_predicate")
        if any(_raw_affiliation_hit(region, text) for text in raw_texts):
            offer("registry_region", region.slug, "raw_affiliation")
    return found


def _atomic_write_parquet(table: pa.Table, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    os.close(handle)
    try:
        pq.write_table(table, tmp_name, compression="zstd")
        os.replace(tmp_name, path)
    finally:
        Path(tmp_name).unlink(missing_ok=True)


def build_partition(
    raw_dir: str | Path = DEFAULT_RAW_DIR,
    out_dir: str | Path = DEFAULT_OUT_DIR,
    regions: Sequence[Region] | None = None,
) -> PartitionResult:
    """Stream every raw page and write both tables atomically. Latest page wins per work."""
    pages = raw_page_paths(raw_dir)
    if not pages:
        raise NoRawStoreError(f"no raw pages under {Path(raw_dir) / 'pages'}")
    # Filename order is the override contract: zdelta pages follow seed pages.
    headers = [(_read_header(path), path) for path in pages]
    query_identities = {
        (str(header.get("query_version")), str(header.get("query_hash"))) for header, _ in headers
    }
    if len(query_identities) != 1:
        raise ValueError(f"raw pages mix query identities: {sorted(query_identities)}")

    if regions is None:
        regions = load_registry(scope.REGISTRY_PATH).regions
    # Registry institution ids are read once per run, not once per work.
    institution_ids = {
        region.slug: scope.region_institution_ids(region)
        for region in regions
        if region.predicate is not None and region.predicate.institution_registry
    }
    rows: dict[str, dict[str, Any]] = {}
    bases: dict[str, dict[tuple[str, str], str]] = {}
    winner: dict[str, int] = {}  # work_id -> index in ``headers`` of the page that wins
    skipped = 0
    tombstones = load_tombstones(tombstone_path_for(raw_dir))
    for ordinal, (header, path) in enumerate(headers):
        for work in _read_works(path, tombstones):
            row = work_row(work, header)
            if row is None:
                skipped += 1
                continue
            rows[row["work_id"]] = row
            bases[row["work_id"]] = work_region_bases(work, regions, institution_ids)
            winner[row["work_id"]] = ordinal

    works = [rows[key] for key in sorted(rows)]
    region_rows = [
        {"work_id": work_id, "region_kind": kind, "region_code": code, "basis": basis}
        for work_id in sorted(bases)
        for (kind, code), basis in sorted(bases[work_id].items())
    ]
    authorships = _authorship_table(headers, winner, tombstones)
    works_table = pa.Table.from_pylist(works, schema=WORKS_SCHEMA)
    institutions = institutions_table(authorships, works_table)
    raw_fields = _work_raw_fields_table(headers, (row["work_id"] for row in works), tombstones)
    work_funders = _work_funders_table(headers, winner, tombstones)

    out = Path(out_dir)
    works_path = out / WORKS_FILE
    regions_path = out / WORK_REGIONS_FILE
    authorships_path = out / AUTHORSHIPS_FILE
    institutions_path = out / INSTITUTIONS_FILE
    raw_fields_path = out / WORK_RAW_FIELDS_FILE
    work_funders_path = out / WORK_FUNDERS_FILE
    _atomic_write_parquet(works_table, works_path)
    _atomic_write_parquet(
        pa.Table.from_pylist(region_rows, schema=WORK_REGIONS_SCHEMA), regions_path
    )
    _atomic_write_parquet(authorships, authorships_path)
    _atomic_write_parquet(institutions, institutions_path)
    _atomic_write_parquet(raw_fields, raw_fields_path)
    _atomic_write_parquet(work_funders, work_funders_path)
    return PartitionResult(
        len(works),
        len(region_rows),
        skipped,
        works_path,
        regions_path,
        authorships=authorships.num_rows,
        institutions=institutions.num_rows,
        authorships_path=authorships_path,
        institutions_path=institutions_path,
        work_raw_fields_path=raw_fields_path,
        work_funders_path=work_funders_path,
    )


def _work_funders_table(
    headers: Sequence[tuple[Mapping[str, Any], Path]],
    winner: Mapping[str, int],
    tombstones: Mapping[str, Mapping[str, Any]],
) -> pa.Table:
    """Funder acknowledgements from the same winning active record as each work."""
    rows: list[dict[str, Any]] = []
    for ordinal, (_, path) in enumerate(headers):
        page_works: dict[str, Mapping[str, Any]] = {}
        for work in _read_works(path, tombstones):
            work_id = _short_id(work.get("id"))
            if work_id is not None and winner.get(work_id) == ordinal:
                page_works[work_id] = work
        for work_id, work in page_works.items():
            funders: dict[str, dict[str, Any]] = {}
            for item in work.get("funders") or []:
                if not isinstance(item, Mapping):
                    continue
                funder_id = _short_id(item.get("id"))
                if funder_id:
                    funders.setdefault(
                        funder_id, {"name": _text(item.get("display_name")), "awards": []}
                    )
            for item in work.get("awards") or []:
                if not isinstance(item, Mapping):
                    continue
                funder_id = _short_id(item.get("funder_id"))
                if not funder_id:
                    continue
                funder = funders.setdefault(
                    funder_id,
                    {"name": _text(item.get("funder_display_name")), "awards": []},
                )
                if not funder["name"]:
                    funder["name"] = _text(item.get("funder_display_name")) or _text(
                        item.get("display_name")
                    )
                award_id = _text(item.get("funder_award_id"))
                if award_id:
                    bounded = award_id[:80]
                    if bounded not in funder["awards"]:
                        funder["awards"].append(bounded)
            for funder_id, info in sorted(funders.items()):
                rows.append(
                    {
                        "work_id": work_id,
                        "funder_id": funder_id,
                        "funder_name": info["name"],
                        "award_ids": info["awards"][:10],
                    }
                )
    rows.sort(key=lambda row: (row["work_id"], row["funder_id"]))
    return pa.Table.from_pylist(rows, schema=WORK_FUNDERS_SCHEMA)


def _authorship_table(
    headers: Sequence[tuple[Mapping[str, Any], Path]],
    winner: Mapping[str, int],
    tombstones: Mapping[str, Mapping[str, Any]],
) -> pa.Table:
    """Authorship rows from the winning record of each work (second pass over the pages).

    Pages are re-read in the same order as the works pass; a line contributes only when its page
    is the winning page for its work. Within one page the last line for a work wins, as in works.
    """
    batches: list[pa.Table] = []
    pending: list[dict[str, Any]] = []
    for ordinal, (_, path) in enumerate(headers):
        page_works: dict[str, Mapping[str, Any]] = {}
        for work in _read_works(path, tombstones):
            work_id = _short_id(work.get("id"))
            if work_id is not None and winner.get(work_id) == ordinal:
                page_works[work_id] = work
        for work in page_works.values():
            pending.extend(authorship_rows(work))
        if len(pending) >= AUTHORSHIP_FLUSH_ROWS:
            batches.append(pa.Table.from_pylist(pending, schema=AUTHORSHIPS_SCHEMA))
            pending = []
    if pending or not batches:
        batches.append(pa.Table.from_pylist(pending, schema=AUTHORSHIPS_SCHEMA))
    return pa.concat_tables(batches)


def _work_raw_fields_table(
    pages: Sequence[tuple[Mapping[str, Any], Path]],
    wanted_ids: Iterable[str],
    tombstones: Mapping[str, Mapping[str, Any]],
) -> pa.Table:
    """Raw-field oracle order: fetch-time header order, independent of partition winners."""
    wanted = set(wanted_ids)
    # Lazy import avoids the global_graphs -> global_partition dependency cycle.
    from atlas.build.region_export import _GLOBAL_TRACKING_START, _raw_fields
    from atlas.build.region_export import _text as _raw_text

    found: dict[str, Any] = {}
    earliest: dict[str, tuple[datetime, str]] = {}
    ordered = sorted(
        pages,
        key=lambda item: (str(item[0].get("fetched_utc") or ""), item[1].name),
    )
    for header, path in ordered:
        fetched_utc = str(header.get("fetched_utc") or "")
        try:
            fetched_at = datetime.fromisoformat(fetched_utc.replace("Z", "+00:00"))
        except ValueError:
            fetched_at = datetime.min.replace(tzinfo=UTC)
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.replace(tzinfo=UTC)
        for raw_work in _read_works(path):
            work = active_work(raw_work, tombstones)
            if work is None:
                continue
            work_id = _short_id(work.get("id"))
            if work_id not in wanted:
                continue
            found[work_id] = _raw_fields(work)
            previous = earliest.get(work_id)
            if previous is None or fetched_at < previous[0]:
                earliest[work_id] = (fetched_at, fetched_utc)

    rows: list[dict[str, Any]] = []
    for work_id in sorted(found):
        fields = found[work_id]
        earliest_at, fetched_utc = earliest[work_id]
        first_seen = fetched_utc if earliest_at >= _GLOBAL_TRACKING_START else ""
        fields = replace(fields, first_seen=first_seen)
        rows.append(
            {
                "work_id": work_id,
                "abstract": _raw_text(fields.abstract),
                "topic_names": list(fields.topic_names),
                "primary_topic_name": _raw_text(fields.primary_topic_name) or "",
                "journal": _raw_text(fields.journal),
                "is_oa": fields.is_oa,
                "oa_url": _raw_text(fields.oa_url),
                "first_seen": fields.first_seen,
                "cited_by_year": [
                    {"year": year, "count": count} for year, count in fields.cited_by_year
                ],
            }
        )
    return pa.Table.from_pylist(rows, schema=WORK_RAW_FIELDS_SCHEMA)


def check_outputs(out_dir: str | Path = DEFAULT_OUT_DIR) -> list[str]:
    """Schema, uniqueness, label and referential problems in partition tables (empty = pass)."""
    out = Path(out_dir)
    problems: list[str] = []
    works_path, regions_path = out / WORKS_FILE, out / WORK_REGIONS_FILE
    authorships_path, institutions_path = out / AUTHORSHIPS_FILE, out / INSTITUTIONS_FILE
    raw_fields_path = out / WORK_RAW_FIELDS_FILE
    work_funders_path = out / WORK_FUNDERS_FILE
    for path in (
        works_path,
        regions_path,
        authorships_path,
        institutions_path,
        raw_fields_path,
        work_funders_path,
    ):
        if not path.exists():
            return [f"missing {path}"]
    try:
        works = pq.read_table(works_path)
        regions = pq.read_table(regions_path)
        authorships = pq.read_table(authorships_path)
        institutions = pq.read_table(institutions_path)
        raw_fields = pq.read_table(raw_fields_path)
        work_funders = pq.read_table(work_funders_path)
    except (OSError, pa.ArrowException) as error:
        return [f"cannot read partition output: {error}"]
    if not works.schema.equals(WORKS_SCHEMA, check_metadata=False):
        problems.append("works.parquet schema differs from WORKS_SCHEMA")
    if not regions.schema.equals(WORK_REGIONS_SCHEMA, check_metadata=False):
        problems.append("work_regions.parquet schema differs from WORK_REGIONS_SCHEMA")
    if not authorships.schema.equals(AUTHORSHIPS_SCHEMA, check_metadata=False):
        problems.append("authorships.parquet schema differs from AUTHORSHIPS_SCHEMA")
    if not institutions.schema.equals(INSTITUTIONS_SCHEMA, check_metadata=False):
        problems.append("institutions.parquet schema differs from INSTITUTIONS_SCHEMA")
    if not (
        raw_fields.schema.equals(WORK_RAW_FIELDS_SCHEMA, check_metadata=False)
        or raw_fields.schema.equals(_LEGACY_WORK_RAW_FIELDS_SCHEMA, check_metadata=False)
    ):
        problems.append("work_raw_fields.parquet schema differs from WORK_RAW_FIELDS_SCHEMA")
    if not work_funders.schema.equals(WORK_FUNDERS_SCHEMA, check_metadata=False):
        problems.append("work_funders.parquet schema differs from WORK_FUNDERS_SCHEMA")
    if problems:
        return problems
    work_ids = works.column("work_id").to_pylist()
    if any(not value for value in work_ids):
        problems.append("works.work_id has empty values")
    if len(set(work_ids)) != len(work_ids):
        problems.append("works.work_id is not unique")
    raw_work_ids = raw_fields.column("work_id").to_pylist()
    if any(not value for value in raw_work_ids):
        problems.append("work_raw_fields.work_id has empty values")
    if len(set(raw_work_ids)) != len(raw_work_ids):
        problems.append("work_raw_fields.work_id is not unique")
    if set(raw_work_ids) != set(work_ids):
        problems.append("work_raw_fields work IDs differ from works.work_id")
    funder_keys = list(
        zip(
            work_funders.column("work_id").to_pylist(),
            work_funders.column("funder_id").to_pylist(),
            strict=True,
        )
    )
    if len(set(funder_keys)) != len(funder_keys):
        problems.append("work_funders has duplicate (work_id, funder_id) rows")
    if set(work_funders.column("work_id").to_pylist()) - set(work_ids):
        problems.append("work_funders rows point at unknown works")
    if any(not work_id or not funder_id for work_id, funder_id in funder_keys):
        problems.append("work_funders has empty work_id or funder_id values")
    award_lists = work_funders.column("award_ids").to_pylist()
    if any(
        len(awards or []) > 10 or any(not award or len(award) > 80 for award in awards or [])
        for awards in award_lists
    ):
        problems.append("work_funders award_ids exceed the 10-item/80-character bounds")
    statuses = set(works.column("screening_status").to_pylist())
    if statuses - {SCREENING_UNSCREENED}:
        problems.append(f"works with a screening label other than unscreened: {sorted(statuses)}")
    kinds = set(regions.column("region_kind").to_pylist())
    if kinds - set(REGION_KINDS):
        problems.append(f"unknown region_kind values: {sorted(kinds)}")
    bases = set(regions.column("basis").to_pylist())
    if bases - set(BASES):
        problems.append(f"unknown basis values: {sorted(bases)}")
    keys = list(
        zip(
            regions.column("work_id").to_pylist(),
            regions.column("region_kind").to_pylist(),
            regions.column("region_code").to_pylist(),
            strict=True,
        )
    )
    if len(set(keys)) != len(keys):
        problems.append("work_regions has duplicate (work_id, region_kind, region_code) rows")
    orphans = set(regions.column("work_id").to_pylist()) - set(work_ids)
    if orphans:
        problems.append(f"work_regions rows point at {len(orphans)} unknown works")
    problems.extend(_check_authorships(works, authorships, institutions))
    return problems


def read_work_raw_fields(
    path: str | Path, work_ids: Iterable[str] | None = None
) -> dict[str, dict[str, Any]]:
    """Read side-table rows, optionally restricting the result to canonical work IDs."""
    table = pq.read_table(path)
    legacy_schema = table.schema.equals(_LEGACY_WORK_RAW_FIELDS_SCHEMA, check_metadata=False)
    if legacy_schema:
        table = table.append_column(
            "cited_by_year",
            pa.nulls(table.num_rows, type=WORK_RAW_FIELDS_SCHEMA.field("cited_by_year").type),
        )
    elif not table.schema.equals(WORK_RAW_FIELDS_SCHEMA, check_metadata=False):
        raise ValueError(f"{path}: schema differs from WORK_RAW_FIELDS_SCHEMA")
    wanted = None if work_ids is None else set(work_ids)
    result: dict[str, dict[str, Any]] = {}
    for row in table.to_pylist():
        work_id = row["work_id"]
        if wanted is None or work_id in wanted:
            result[work_id] = row
    return result


def _check_authorships(works: pa.Table, authorships: pa.Table, institutions: pa.Table) -> list[str]:
    """Referential and count invariants for the authorship and institution tables."""
    problems: list[str] = []
    work_ids = set(works.column("work_id").to_pylist())
    orphans = set(authorships.column("work_id").to_pylist()) - work_ids
    if orphans:
        problems.append(f"authorships rows point at {len(orphans)} unknown works")
    inst_ids = institutions.column("institution_id").to_pylist()
    if any(not value for value in inst_ids) or len(set(inst_ids)) != len(inst_ids):
        problems.append("institutions.institution_id is empty or not unique")
    with_inst = authorships.filter(pc.is_valid(authorships.column("institution_id")))
    expected = with_inst.group_by("institution_id").aggregate(
        [("work_id", "count_distinct"), ("author_id", "count_distinct")]
    )
    want = {
        row["institution_id"]: (row["work_id_count_distinct"], row["author_id_count_distinct"])
        for row in expected.to_pylist()
    }
    got = {
        row["institution_id"]: (row["works_n"], row["authors_n"])
        for row in institutions.to_pylist()
    }
    if set(want) != set(got):
        problems.append("institutions do not match the institution ids in authorships")
    elif want != got:
        problems.append("institutions.works_n or authors_n differ from authorships")
    return problems


def summarize(out_dir: str | Path = DEFAULT_OUT_DIR, top: int = 10) -> dict[str, Any]:
    """Headline counts from the two tables: works, pmid, top countries, default-region works."""
    out = Path(out_dir)
    works = pq.read_table(out / WORKS_FILE, columns=["work_id", "pmid"])
    regions = pq.read_table(out / WORK_REGIONS_FILE)
    authorships = pq.read_table(out / AUTHORSHIPS_FILE, columns=["author_id", "institution_id"])
    institutions = pq.read_table(out / INSTITUTIONS_FILE, columns=["institution_id"])
    author_ids = authorships.column("author_id")
    country_rows = regions.filter(pc.equal(regions.column("region_kind"), "country"))
    per_country = Counter(country_rows.column("region_code").to_pylist())
    default_slug = scope.DEFAULT_REGION_SLUG
    default_rows = regions.filter(
        pc.and_(
            pc.equal(regions.column("region_kind"), "registry_region"),
            pc.equal(regions.column("region_code"), default_slug),
        )
    )
    return {
        "works": works.num_rows,
        "works_with_pmid": sum(1 for value in works.column("pmid").to_pylist() if value),
        "top_countries": sorted(per_country.items(), key=lambda kv: (-kv[1], kv[0]))[:top],
        "default_region_works": default_rows.num_rows,
        "default_region": default_slug,
        "authorships": authorships.num_rows,
        "distinct_authors": pc.count_distinct(author_ids).as_py(),
        "null_author_id_share": (
            pc.sum(pc.is_null(author_ids).cast(pa.int64())).as_py() / authorships.num_rows
            if authorships.num_rows
            else 0.0
        ),
        "institutions": institutions.num_rows,
    }
