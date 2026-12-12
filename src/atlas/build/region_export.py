"""Build reference-schema payloads for a non-default registry region (offline).

Reads the ignored global partition (PLAT-4b) and builds, for one registry region with a single
country code, the files the reference institution pages read:

- ``institutions.json`` (list of institutions, same keys as the reference builder),
- ``index.json`` (only the works and authors those institutions reference),
- ``institution_works/<inst_id>.json`` (one file per institution: experts and works).
- ``work_text/abstracts.json`` (work id to abstract text; the drawer loads it on first use).

Rules follow ``scripts/build_export_site.py`` (``_institution_experts``,
``_write_institution_works``) and ``docs/GLOBAL_PARITY.md`` section 3b.
Differences, all recorded in the ``method`` note:

- Works are region works (``work_regions`` rows of kind ``country`` with the region's ISO code).
  Every work carries ``screening_status: "unscreened_query_hit"``; ``plastic_related`` is null
  because no relevance review exists outside the reference region.
- Region screening is unavailable: every work is an unscreened query hit and
  ``plastic_related`` remains null. Paid author career metrics are read from the optional
  ``data/interim/region_author_metrics.json`` cache; work-based plastics counts are computed
  from the region's query-hit works.
  ``journal``, ``is_oa`` and ``oa_url`` come from the latest raw page, with the rules of
  ``atlas.ingest.normalize`` (GP-SCALE-6); no other OpenAlex field is copied beyond the reference.
  ``domain_tags`` and ``facet_tags`` come from the reference rule labeller (``atlas.nlp.labels``)
  run on title and abstract, with the OpenAlex topic names, as the reference pipeline does. The
  abstract comes from the latest raw page: labelling uses it in memory, and
  ``work_text/abstracts.json`` holds the clean text (shared abstracts left out, contacts redacted).
  Authors take the union of their region works' domain tags; institutions take the union of
  their works' domain and facet tags. Expert topics use the OpenAlex primary topic name instead.
- ``atlas_type`` maps the OpenAlex institution type to the reference vocabulary. Education and
  government institutions map to ``other`` because the partition does not say whether they are
  public or private, or which government level they belong to.
- ``lat``, ``lon`` and ``city`` are null (not in the partition).

Offline and deterministic: the same inputs give byte-identical JSON (sorted keys, compact
separators, LF, trailing newline), as ``export_site._atomic_json`` writes it.
"""

from __future__ import annotations

import gzip
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from atlas.build import expert_metrics
from atlas.build.export_site import _redact_contacts
from atlas.build.global_graphs import (  # _iter_works is re-exported for other raw readers
    _abstract_text,
    _iter_works,  # noqa: F401
    _ordered_pages,
    _short_id,
)
from atlas.build.region_pages import SCREENING_STATUS, read_work_countries
from atlas.ingest import global_partition
from atlas.ingest.abstract_qc import misattached_abstract_ids
from atlas.ingest.global_delta import (
    active_work,
    canonical_work_id,
    load_tombstones,
    tombstone_path_for,
)
from atlas.nlp.labels import (
    PLASTIC_CHEMICALS_TAG,
    _load_yaml,
    _raw_topic_info,
    _taxonomy_tags,
    always_relevant,
    classify_plastic_text,
)

# Same value as atlas.build.export_site.SCHEMA_VERSION (test_region_export pins it).
SCHEMA_VERSION = "s3.1"
EXPERTS_PER_INSTITUTION = 150
TOP_EXPERTS = 3
TOP_TOPICS = 5
REGION_BUDGET_BYTES = 20_000_000
OTHER_ATLAS_TYPE = "other"
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_RAW_DIR = REPO_ROOT / "data" / "raw" / "openalex_global"
# Optional career metrics for region authors (scripts/fetch_region_author_metrics.py; ignored).
DEFAULT_AUTHOR_METRICS = REPO_ROOT / "data" / "interim" / "region_author_metrics.json"
DEFAULT_CONFIG_DIR = REPO_ROOT / "config"
_OPENALEX_WORK = re.compile(r"https://openalex[.]org/([^\"/]+)")
# The initial global backfill established the living map; later fetches count as additions.
GLOBAL_TRACKING_START_UTC = "2026-11-26T00:00:00+00:00"
_GLOBAL_TRACKING_START = datetime.fromisoformat(GLOBAL_TRACKING_START_UTC)

# OpenAlex institution ``type`` -> reference atlas_type. The nonprofit/NGO group matches the ROR
# rule in atlas.ingest.institutions.classify_atlas_type. Anything absent (education, government,
# other) falls back to ``other``.
ATLAS_TYPE_BY_OPENALEX_TYPE = {
    "company": "company",
    "nonprofit": "nonprofit/NGO",
    "funder": "nonprofit/NGO",
    "facility": "nonprofit/NGO",
    "archive": "nonprofit/NGO",
    "healthcare": "nonprofit/NGO",
}

# Evidence page (GP-8): the publication table's rows, one compact row per region work. Same shape as
# the reference works_detail.json rows (export_site._write_evidence_works). Abstract text lives in
# ABSTRACTS_FILE; ``has_abstract`` says whether a work has an entry there. Authors per work
# match the reference limit.
WORKS_DETAIL_FILE = "works_detail.json"
FUNDING_WORKS_FILE = "funding_works.json"
FUNDING_WORKS_BUDGET_BYTES = 2_000_000
ABSTRACTS_FILE = "work_text/abstracts.json"
DETAIL_AUTHORS_PER_WORK = 20
WORKS_DETAIL_ROW_KEYS = frozenset(
    {
        "work_id",
        "title",
        "year",
        "pub_date",
        "first_seen",
        "doi",
        "journal",
        "type",
        "cited_by_count",
        "is_oa",
        "oa_url",
        "plastic_related",
        "ca_led",
        "domain_tags",
        "facet_tags",
        "authors",
        "author_count",
        "has_abstract",
    }
)
# Bundle folder written next to index.json (the evidence page's facet index, AT-4 layout).
BUNDLE_FOLDER = "bundle"

METHOD_NOTE = (
    "Region export (GP-5). Works are region works (country work_regions rows) and are unscreened "
    "query hits (screening_status). plastic_related and reference-only fields are null; "
    "domain_tags and facet_tags come from the reference rule labeller (title and abstract, with "
    "OpenAlex topic names); lat, lon and city are null. atlas_type maps the "
    "OpenAlex type (education and government map to other). Author topics are OpenAlex primary "
    "topics."
)

# Reference key sets (checked against the reference region's data by tests/fixtures/region_export).
INSTITUTIONS_FILE_KEYS = frozenset({"generated_at", "institutions", "schema_version"})
INSTITUTION_KEYS = frozenset(
    {
        "atlas_type",
        "author_count",
        "ca_flag",
        "city",
        "domain_tags",
        "inst_id",
        "lat",
        "lon",
        "name",
        "region",
        "ror",
        "top_experts",
        "work_count",
        "years",
    }
)
TOP_EXPERT_KEYS = frozenset({"author_id", "in_atlas_index", "name", "topic", "works"})
INDEX_FILE_KEYS = frozenset({"authors", "counts", "generated_at", "schema_version", "works"})
INDEX_WORK_KEYS = frozenset(
    {
        "author_ids",
        "ca_any_author",
        "ca_led",
        "cited_by_count",
        "domain_tags",
        "facet_tags",
        "institution_ids",
        "needs_review",
        "plastic_related",
        "plastic_tier",
        "screening_status",
        "study_type",
        "title",
        "type",
        "work_id",
        "year",
    }
)
INDEX_AUTHOR_KEYS = frozenset(
    {
        "author_id",
        "ca_plastic_works_count",
        "ca_works_count",
        "cited_by_count",
        "current_in_ca",
        "domain_tags",
        "early_career",
        "first_pub_year",
        "first_year",
        "h_index",
        "institution_ids",
        "last_ca_year",
        "last_year",
        "m_quotient",
        "name",
        "orcid",
        "plastic_basis",
        "plastic_citations",
        "plastic_works_count",
        "primary_affiliations",
        "rising_pct",
        "rising_score",
        "work_count",
        "work_ids",
    }
)
INSTITUTION_WORKS_FILE_KEYS = frozenset({"experts", "institution", "schema_version", "works"})
INSTITUTION_WORKS_INSTITUTION_KEYS = (INSTITUTION_KEYS - {"top_experts", "years"}) | {"scope"}
EXPERT_KEYS = frozenset(
    {
        "author_id",
        "first_year",
        "h_index",
        "in_atlas_index",
        "last_year",
        "name",
        "plastic_citations",
        "plastic_works_count",
        "topics",
        "works_at_institution",
        "years",
    }
)
FULL_WORK_KEYS = INDEX_WORK_KEYS | {
    "abstract",
    "author_names",
    "doi",
    "is_oa",
    "journal",
    "last_updated",
    "license",
    "oa_status",
    "oa_url",
    "openalex_topics",
    "primary_topic",
    "pub_date",
}
# Top-level keys of institutions.json and index.json; "method" is the region-only note.
TOP_LEVEL_EXTRA_KEYS = frozenset({"method"})
# Author files (GP-2): the reference region's author-file layout, with its region-only values null.
# An author gets a file (and an index row and in_atlas_index true) only with MIN_AUTHOR_WORKS works.
MIN_AUTHOR_WORKS = 2
AUTHOR_FILES_FOLDER = "authors"
AUTHOR_FILE_TOP_KEYS = frozenset({"author", "schema_version", "works"})
AUTHOR_FILE_KEYS = INDEX_AUTHOR_KEYS | {"affiliation_history", "citations_by_year"}
# Author-file works carry only the keys the profile drawer and the expert pages read (GP-SCALE-2).
# A key whose value is None is omitted, except the always-kept keys below.
AUTHOR_FILE_WORK_KEYS = frozenset(
    {
        "abstract",
        "author_count",
        "author_ids",
        "author_institution_ids",
        "authors",
        "ca_any_author",
        "ca_led",
        "cited_by_count",
        "doi",
        "domain_tags",
        "facet_tags",
        "institution_ids",
        "journal",
        "oa_url",
        "plastic_related",
        "title",
        "work_id",
        "year",
    }
)
AUTHOR_FILE_WORK_REQUIRED_KEYS = frozenset({"authors", "author_ids", "title", "work_id", "year"})

WORK_COLUMNS = [
    "work_id",
    "title",
    "publication_year",
    "publication_date",
    "type",
    "primary_topic_name",
    "cited_by_count",
    "doi",
]
AUTHORSHIP_COLUMNS = [
    "work_id",
    "author_position",
    "author_id",
    "author_name",
    "author_orcid",
    "institution_id",
    "institution_country",
    "author_countries",
]


@dataclass(frozen=True)
class RawWorkFields:
    """Inputs from a work's latest raw page plus its earliest fetch time."""

    abstract: str | None = None
    topic_names: tuple[str, ...] = ()
    primary_topic_name: str = ""
    journal: str | None = None
    is_oa: bool = False
    oa_url: str | None = None
    first_seen: str = ""
    cited_by_year: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True)
class RegionInputs:
    """Partition rows for the region plus the labeller inputs (raw fields, rule configs)."""

    works: list[Mapping[str, Any]]
    work_regions: list[Mapping[str, Any]]
    authorships: list[Mapping[str, Any]]
    institutions: list[Mapping[str, Any]]
    raw: Mapping[str, RawWorkFields] = field(default_factory=dict)
    query_config: Mapping[str, Any] = field(default_factory=dict)
    taxonomy: Mapping[str, Any] = field(default_factory=dict)
    work_funders: list[Mapping[str, Any]] | None = None


@dataclass(frozen=True)
class RegionExport:
    """The payloads for one region. ``files()`` maps repo-relative names under the region folder."""

    slug: str
    institutions: dict[str, Any]
    index: dict[str, Any]
    institution_works: dict[str, dict[str, Any]] = field(default_factory=dict)
    author_files: dict[str, dict[str, Any]] = field(default_factory=dict)
    works_detail: dict[str, Any] | None = None
    abstracts: dict[str, Any] | None = None
    funding_works: dict[str, Any] | None = None

    def files(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {
            "institutions.json": self.institutions,
            "index.json": self.index,
        }
        if self.works_detail is not None:
            out[WORKS_DETAIL_FILE] = self.works_detail
        if self.abstracts is not None:
            out[ABSTRACTS_FILE] = self.abstracts
        if self.funding_works is not None:
            out[FUNDING_WORKS_FILE] = self.funding_works
        for inst_id, payload in self.institution_works.items():
            out[f"institution_works/{inst_id}.json"] = payload
        for author_id, payload in self.author_files.items():
            out[f"{AUTHOR_FILES_FOLDER}/{author_id}.json"] = payload
        return out


def encode(payload: Mapping[str, Any]) -> bytes:
    """The reference JSON format: sorted keys, compact separators, ASCII, LF, trailing newline."""
    text = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
    return text.encode("utf-8")


def _text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _country(value: object) -> str | None:
    text = _text(value)
    return text.upper() if text and len(text) == 2 and text.isalpha() else None


def atlas_type_for(openalex_type: object) -> str:
    key = (_text(openalex_type) or "").casefold()
    return ATLAS_TYPE_BY_OPENALEX_TYPE.get(key, OTHER_ATLAS_TYPE)


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _raw_fields(record: Mapping[str, Any]) -> RawWorkFields:
    topic_names, primary = _raw_topic_info(record)
    # Same rules as atlas.ingest.normalize: primary location for the journal, best OA location
    # (else primary) for the landing page, and open_access before the work-level flag.
    source = _mapping(_mapping(record.get("primary_location")).get("source"))
    location = _mapping(record.get("best_oa_location") or record.get("primary_location"))
    open_access = _mapping(record.get("open_access"))
    cited_by_year = tuple(
        sorted(
            (entry["year"], entry["cited_by_count"])
            for entry in record.get("counts_by_year") or ()
            if isinstance(entry, Mapping)
            and isinstance(entry.get("year"), int)
            and not isinstance(entry.get("year"), bool)
            and isinstance(entry.get("cited_by_count"), int)
            and not isinstance(entry.get("cited_by_count"), bool)
        )
    )
    return RawWorkFields(
        abstract=_text(_abstract_text(record.get("abstract_inverted_index"))),
        topic_names=tuple(topic_names.values()),
        primary_topic_name=primary,
        journal=_text(source.get("display_name")),
        is_oa=bool(open_access.get("is_oa", record.get("is_oa", False))),
        oa_url=(
            _text(open_access.get("oa_url"))
            or _text(location.get("landing_page_url"))
            or _text(location.get("pdf_url"))
        ),
        cited_by_year=cited_by_year,
    )


def raw_fields_from_row(values: Mapping[str, Any]) -> RawWorkFields:
    """Convert one ``work_raw_fields.parquet`` row (see global_partition) to ``RawWorkFields``."""
    return RawWorkFields(
        abstract=values.get("abstract"),
        topic_names=tuple(values.get("topic_names") or ()),
        primary_topic_name=values.get("primary_topic_name") or "",
        journal=values.get("journal"),
        is_oa=bool(values.get("is_oa", False)),
        oa_url=values.get("oa_url"),
        first_seen=values.get("first_seen") or "",
        cited_by_year=tuple(
            (entry["year"], entry["count"])
            for entry in values.get("cited_by_year") or ()
            if isinstance(entry, Mapping)
            and isinstance(entry.get("year"), int)
            and not isinstance(entry.get("year"), bool)
            and isinstance(entry.get("count"), int)
            and not isinstance(entry.get("count"), bool)
        ),
    )


def read_raw_fields(raw_dir: str | Path, work_ids: AbstractSet[str]) -> dict[str, RawWorkFields]:
    """Read latest fields and earliest post-baseline fetch time for the wanted works."""
    wanted = set(work_ids)
    found: dict[str, RawWorkFields] = {}
    earliest_by_work: dict[str, tuple[datetime, str]] = {}
    headers, _, _ = _ordered_pages(raw_dir)
    tombstones = load_tombstones(tombstone_path_for(raw_dir))
    wanted_ids = set(wanted)
    wanted_ids.update(
        removed_id
        for removed_id in tombstones
        if canonical_work_id(removed_id, tombstones) in wanted
    )
    for header, path in headers:
        fetched_utc = str(header.get("fetched_utc") or "")
        try:
            fetched_at = datetime.fromisoformat(fetched_utc.replace("Z", "+00:00"))
        except ValueError:
            # A page with no usable fetch time cannot prove a work is new: treat it as baseline.
            fetched_at = datetime.min.replace(tzinfo=UTC)
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.replace(tzinfo=UTC)
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            handle.readline()  # page_header
            records = (
                json.loads(line)
                for line in handle
                if line.strip()
                and any(work_id in wanted_ids for work_id in _OPENALEX_WORK.findall(line))
            )
            for record in records:
                record = active_work(record, tombstones)
                if record is None:
                    continue
                work_id = _short_id(record.get("id"))
                if work_id in wanted:
                    found[work_id] = _raw_fields(record)
                    prior = earliest_by_work.get(work_id)
                    if prior is None or fetched_at < prior[0]:
                        earliest_by_work[work_id] = (fetched_at, fetched_utc)
    for work_id, (fetched_at, fetched_utc) in earliest_by_work.items():
        first_seen = fetched_utc if fetched_at >= _GLOBAL_TRACKING_START else ""
        found[work_id] = replace(found[work_id], first_seen=first_seen)
    return found


def read_inputs(
    partition_dir: str | Path,
    iso: str,
    *,
    raw_dir: str | Path = DEFAULT_RAW_DIR,
    raw_fields_path: str | Path | None = None,
    config_dir: str | Path = DEFAULT_CONFIG_DIR,
) -> RegionInputs:
    """Read the partition files for one country code, filtering works and authorships by region.

    Also reads each region work's raw-field side-table values and the rule configs
    (``queries.yml``, ``taxonomy.yml``) that the reference labeller uses. ``raw_dir`` remains in
    the signature for callers of the former page-scanning implementation; it is not read here.
    """
    folder = Path(partition_dir)
    side_table = (
        Path(raw_fields_path) if raw_fields_path is not None else folder / "work_raw_fields.parquet"
    )
    if not side_table.is_file():
        raise FileNotFoundError(
            f"Missing work raw-fields side table: {side_table}. Rebuild the global partition first."
        )
    work_regions = pq.read_table(folder / "work_regions.parquet").to_pylist()
    region_ids = sorted(
        work_id
        for work_id, codes in read_work_countries(work_regions).items()
        if iso.upper() in codes
    )
    if region_ids:
        works = pq.read_table(
            folder / "works.parquet", columns=WORK_COLUMNS, filters=[("work_id", "in", region_ids)]
        ).to_pylist()
        authorships = pq.read_table(
            folder / "authorships.parquet",
            columns=AUTHORSHIP_COLUMNS,
            filters=[("work_id", "in", region_ids)],
        ).to_pylist()
    else:
        works, authorships = [], []
    institutions = [
        row
        for row in pq.read_table(folder / "institutions.parquet").to_pylist()
        if _country(row.get("country_code")) == iso.upper()
    ]
    raw_rows = global_partition.read_work_raw_fields(
        side_table, work_ids={w["work_id"] for w in works}
    )
    raw = {work_id: raw_fields_from_row(values) for work_id, values in raw_rows.items()}
    work_funders_path = folder / global_partition.WORK_FUNDERS_FILE
    work_funders = (
        pq.read_table(work_funders_path).to_pylist() if work_funders_path.is_file() else None
    )
    return RegionInputs(
        works=works,
        work_regions=work_regions,
        authorships=authorships,
        institutions=institutions,
        raw=raw,
        query_config=_load_yaml(Path(config_dir) / "queries.yml"),
        taxonomy=_load_yaml(Path(config_dir) / "taxonomy.yml"),
        work_funders=work_funders,
    )


def _work_tags(
    title: str,
    abstract: str | None,
    raw: RawWorkFields | None,
    query_config: Mapping[str, Any],
    taxonomy: Mapping[str, Any],
) -> tuple[list[str], list[str]]:
    """Domain and facet tags for one work: the reference labeller rule on title and abstract."""
    text = " ".join(value for value in (title, abstract) if value)
    decision = classify_plastic_text(text, query_config)
    tier = decision.tier
    if not decision.related and always_relevant(text, query_config):
        tier = "always"  # the reference owner rule for micro-nano plastics (label_records)
    topic_names = [*(raw.topic_names if raw else ()), raw.primary_topic_name if raw else ""]
    domain_tags, facet_tags = _taxonomy_tags(text, topic_names, taxonomy, title=title)
    if tier == "chemicals-in-plastics":
        domain_tags = sorted({*domain_tags, PLASTIC_CHEMICALS_TAG})
    return domain_tags, facet_tags


def _sorted_union(tag_lists: Iterable[Iterable[str]]) -> list[str]:
    return sorted({tag for tags in tag_lists for tag in tags if tag})


def _ordered(rows: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(
        rows,
        key=lambda r: (
            r.get("author_position") is None,
            r.get("author_position") or 0,
            _text(r.get("author_id")) or "",
            _text(r.get("institution_id")) or "",
        ),
    )


def build_region_export(
    slug: str,
    iso: str,
    inputs: RegionInputs,
    generated_at: str,
    *,
    metrics_path: str | Path = DEFAULT_AUTHOR_METRICS,
    membership_work_ids: Iterable[str] | AbstractSet[str] | None = None,
) -> RegionExport:
    """Build region payloads from partition rows and the optional author metrics cache.

    ``membership_work_ids`` is the aggregate-scope selection seam. When supplied, it replaces
    country membership and intentionally bypasses the country institution filter. Omitting it
    preserves the established single-ISO export byte-for-byte.
    """
    code = iso.upper()
    region_ids = (
        set(membership_work_ids)
        if membership_work_ids is not None
        else {w for w, codes in read_work_countries(inputs.work_regions).items() if code in codes}
    )
    works_by_id = {r["work_id"]: r for r in inputs.works if r["work_id"] in region_ids}
    inst_meta = {
        r["institution_id"]: r
        for r in inputs.institutions
        if _country(r.get("country_code")) == code
    }

    rows_by_work: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in inputs.authorships:
        if row["work_id"] in works_by_id:
            rows_by_work[row["work_id"]].append(row)

    # Institutions of the region that appear on at least one region work; works that list one.
    region_inst = {
        _text(r.get("institution_id"))
        for rows in rows_by_work.values()
        for r in rows
        if _text(r.get("institution_id")) in inst_meta
    }
    included = sorted(
        w
        for w, rows in rows_by_work.items()
        if membership_work_ids is not None
        or any(_text(r.get("institution_id")) in region_inst for r in rows)
    )

    # Per work: ordered distinct authors, institution ids, and a full and index record.
    # Abstracts OpenAlex attached to unrelated works are blanked before labelling (abstract QC).
    abstract_of = {w: inputs.raw[w].abstract if w in inputs.raw else None for w in included}
    shared = misattached_abstract_ids(
        {
            "work_id": w,
            "title": works_by_id[w].get("title"),
            "doi": works_by_id[w].get("doi"),
            "abstract": abstract_of[w],
        }
        for w in included
    )
    work_inst: dict[str, set[str]] = {}
    work_authors: dict[str, list[tuple[str | None, str]]] = {}
    full_work: dict[str, dict[str, Any]] = {}
    works_at: defaultdict[tuple[str, str], set[str]] = defaultdict(set)
    names: dict[str, str] = {}
    for wid in included:
        base = works_by_id[wid]
        seen: set[str] = set()
        ordered_authors: list[tuple[str | None, str]] = []
        insts: set[str] = set()
        for row in _ordered(rows_by_work[wid]):
            aid = _text(row.get("author_id"))
            inst = _text(row.get("institution_id"))
            name = _text(row.get("author_name")) or ""
            if inst:
                insts.add(inst)
            key = aid or f"name:{name}"
            if key not in seen:
                seen.add(key)
                ordered_authors.append((aid, name))
            if aid and name:
                names.setdefault(aid, name)
            if aid and inst:
                works_at[(inst, aid)].add(wid)
        work_inst[wid] = insts
        work_authors[wid] = ordered_authors
        title = _text(base.get("title")) or ""
        abstract = None if wid in shared else abstract_of[wid]
        domain_tags, facet_tags = _work_tags(
            title, abstract, inputs.raw.get(wid), inputs.query_config, inputs.taxonomy
        )
        raw = inputs.raw.get(wid)
        full = {
            "abstract": None,
            "author_ids": [a for a, _ in ordered_authors if a],
            "author_names": [n for _, n in ordered_authors],
            "ca_any_author": None,
            "ca_led": None,
            "cited_by_count": base.get("cited_by_count"),
            "doi": _text(base.get("doi")),
            "domain_tags": domain_tags,
            "facet_tags": facet_tags,
            "institution_ids": sorted(insts),
            "is_oa": raw.is_oa if raw else None,
            "journal": raw.journal if raw else None,
            "last_updated": None,
            "license": None,
            "needs_review": None,
            "oa_status": None,
            "oa_url": raw.oa_url if raw else None,
            "openalex_topics": None,
            "plastic_related": None,
            "plastic_tier": None,
            "primary_topic": _text(base.get("primary_topic_name")),
            "pub_date": _text(base.get("publication_date")),
            "screening_status": SCREENING_STATUS,
            "study_type": None,
            "title": title,
            "type": _text(base.get("type")),
            "work_id": wid,
            "year": base.get("publication_year"),
        }
        assert set(full) == FULL_WORK_KEYS, "full work keys drifted from FULL_WORK_KEYS"
        full_work[wid] = full

    author_metrics = _read_region_author_metrics(metrics_path)
    author_rows = _index_authors(
        included,
        code,
        works_by_id,
        names,
        rows_by_work,
        author_metrics=author_metrics,
        raw=inputs.raw,
    )
    indexed = {a["author_id"] for a in author_rows if a["work_count"] >= MIN_AUTHOR_WORKS}
    authors = [a for a in author_rows if a["author_id"] in indexed]
    for row in authors:
        row["domain_tags"] = _sorted_union(full_work[w]["domain_tags"] for w in row["work_ids"])
    inst_name = {i: _text(m.get("display_name")) or i for i, m in inst_meta.items()}
    author_files = _author_files(
        authors,
        full_work,
        rows_by_work,
        work_authors,
        inst_name,
        author_metrics=author_metrics,
    )

    institutions_out: list[dict[str, Any]] = []
    institution_works: dict[str, dict[str, Any]] = {}
    author_count_by_inst: dict[str, set[str]] = defaultdict(set)
    for inst, aid in works_at:
        author_count_by_inst[inst].add(aid)

    for inst_id in sorted(region_inst):
        meta = inst_meta[inst_id]
        here = sorted(
            (w for w in included if inst_id in work_inst[w]),
            key=lambda w: (-(full_work[w]["year"] or 0), full_work[w]["title"], w),
        )
        years = sorted(
            {full_work[w]["year"] for w in here if isinstance(full_work[w]["year"], int)}
        )
        experts = _experts(inst_id, here, works_at, full_work, names, indexed)
        ror = _text(meta.get("ror")) or ""
        inst_row = {
            "atlas_type": atlas_type_for(meta.get("type")),
            "author_count": len(author_count_by_inst.get(inst_id, set())),
            "ca_flag": False,
            "city": None,
            "domain_tags": _sorted_union(
                [*full_work[w]["domain_tags"], *full_work[w]["facet_tags"]] for w in here
            ),
            "inst_id": inst_id,
            "lat": None,
            "lon": None,
            "name": _text(meta.get("display_name")) or inst_id,
            "region": slug,
            "ror": ror,
            "top_experts": [
                {
                    "author_id": e["author_id"],
                    "in_atlas_index": e["in_atlas_index"],
                    "name": e["name"],
                    "topic": e["topics"][0][0] if e["topics"] else "",
                    "works": e["works_at_institution"],
                }
                for e in experts[:TOP_EXPERTS]
            ],
            "work_count": len(here),
            "years": years,
        }
        institutions_out.append(inst_row)
        institution_works[inst_id] = {
            "experts": experts[:EXPERTS_PER_INSTITUTION],
            "institution": {
                **{k: inst_row[k] for k in inst_row if k not in {"years", "top_experts"}},
                "scope": "region",
            },
            "schema_version": SCHEMA_VERSION,
            "works": [full_work[w] for w in here],
        }

    # Clean abstract text for the drawers. Abstracts OpenAlex attached to unrelated works stay out,
    # as they do for labelling; contacts are redacted as in export_site.
    abstracts: dict[str, str] = {}
    for w in included:
        text = None if w in shared else _text(abstract_of[w])
        if text:
            abstracts[w] = _redact_contacts(text)
    index_works = [{k: full_work[w][k] for k in sorted(INDEX_WORK_KEYS)} for w in sorted(full_work)]
    detail_works = [
        _detail_row(
            full_work[w],
            w in abstracts,
            inputs.raw.get(w, RawWorkFields()).first_seen,
        )
        for w in sorted(full_work)
    ]
    works_detail = {"schema_version": SCHEMA_VERSION, "works": detail_works}
    funding_works = _funding_works_payload(
        slug, generated_at, [full_work[w] for w in sorted(full_work)], inputs.work_funders
    )
    if funding_works is not None:
        funding_bytes = len(encode(funding_works))
        if funding_bytes > FUNDING_WORKS_BUDGET_BYTES:
            import warnings

            warnings.warn(
                f"{slug}/{FUNDING_WORKS_FILE} is {funding_bytes} bytes; "
                f"budget is {FUNDING_WORKS_BUDGET_BYTES} bytes",
                stacklevel=2,
            )
    institutions_payload = {
        "generated_at": generated_at,
        "institutions": institutions_out,
        "method": METHOD_NOTE,
        "schema_version": SCHEMA_VERSION,
    }
    index_payload = {
        "authors": authors,
        "counts": {
            "authors": len(authors),
            "ca_institutions": 0,
            "institutions": len(institutions_out),
            "labeled_works": 0,
            "works": len(index_works),
        },
        "generated_at": generated_at,
        "method": METHOD_NOTE,
        "schema_version": SCHEMA_VERSION,
        "works": index_works,
    }
    return RegionExport(
        slug=slug,
        institutions=institutions_payload,
        index=index_payload,
        institution_works=institution_works,
        author_files=author_files,
        works_detail=works_detail,
        abstracts={"abstracts": abstracts, "schema_version": SCHEMA_VERSION},
        funding_works=funding_works,
    )


def _funding_works_payload(
    slug: str,
    generated_at: str,
    works: Sequence[Mapping[str, Any]],
    work_funders: list[Mapping[str, Any]] | None,
) -> dict[str, Any] | None:
    """Compact index of OpenAlex funder mentions; None means the optional input is absent."""
    if work_funders is None:
        return None
    region_works = {str(row.get("work_id")): row for row in works}
    mentions: defaultdict[str, list[Mapping[str, Any]]] = defaultdict(list)
    names: dict[str, str] = {}
    counts: Counter[str] = Counter()
    for row in work_funders:
        work_id = str(row.get("work_id") or "")
        funder_id = _text(row.get("funder_id"))
        if work_id not in region_works or not funder_id:
            continue
        mentions[work_id].append(row)
        names.setdefault(funder_id, _text(row.get("funder_name")) or funder_id)
        counts[funder_id] += 1
    funder_ids = sorted(counts, key=lambda item: (-counts[item], item))
    funder_index = {funder_id: index for index, funder_id in enumerate(funder_ids)}
    compact_works = []
    for work_id in sorted(mentions):
        rows = sorted(mentions[work_id], key=lambda row: str(row.get("funder_id") or ""))
        award_ids = sorted(
            {
                str(award).strip()[:80]
                for row in rows
                for award in row.get("award_ids") or []
                if isinstance(award, str) and award.strip()
            }
        )[:10]
        work = region_works[work_id]
        compact_works.append(
            [work_id, work.get("year"), [funder_index[row["funder_id"]] for row in rows], award_ids]
        )
    return {
        "schema_version": "funding-works-v1",
        "generated_at": generated_at,
        "source": {
            "name": "OpenAlex",
            "licence": "CC0",
            "note": f"Funder names are acknowledged in published works for {slug}.",
        },
        "funders": [[funder_id, names[funder_id]] for funder_id in funder_ids],
        "works": compact_works,
    }


def _detail_row(
    work: Mapping[str, Any], has_abstract: bool, first_seen: str = ""
) -> dict[str, Any]:
    """One evidence-table row. Region works are unscreened, so plastic_related is null."""
    names = [n for n in work.get("author_names", []) if n]
    return {
        "work_id": work["work_id"],
        "title": work.get("title") or "",
        "year": work.get("year"),
        "pub_date": work.get("pub_date") or "",
        "first_seen": first_seen,
        "doi": work.get("doi") or "",
        "journal": work.get("journal") or "",
        "type": work.get("type") or "",
        "cited_by_count": work.get("cited_by_count") or 0,
        "is_oa": bool(work.get("is_oa")),
        "oa_url": work.get("oa_url") or "",
        "plastic_related": None,
        "ca_led": False,
        "domain_tags": list(work.get("domain_tags", [])),
        "facet_tags": list(work.get("facet_tags", [])),
        "authors": names[:DETAIL_AUTHORS_PER_WORK],
        "author_count": len(names),
        "has_abstract": has_abstract,
    }


def write_bundle(out_dir: str | Path, generated_at: str) -> dict[str, Any]:
    """Write the evidence page's facet bundle (``bundle/``) from the region's ``index.json``.

    Uses the AT-4 bundle builder with no normalized or analytics inputs, so the bundle carries only
    the region's works and their tags. The build is atomic (staging folder, then swap).
    """
    from atlas.build.bundle import build_bundle

    folder = Path(out_dir)
    return build_bundle(folder / "index.json", folder / BUNDLE_FOLDER, generated_at=generated_at)


def _experts(
    inst_id: str,
    work_ids: Sequence[str],
    works_at: Mapping[tuple[str, str], set[str]],
    full_work: Mapping[str, Mapping[str, Any]],
    names: Mapping[str, str],
    indexed: AbstractSet[str],
) -> list[dict[str, Any]]:
    """Authors at one institution, most works first (the reference expert rule without h-index).

    ``in_atlas_index`` is true only for authors with an author file (``indexed``), so the
    institution page links to a profile only where one exists.
    """
    experts: list[dict[str, Any]] = []
    here = set(work_ids)
    for (inst, aid), wids in works_at.items():
        if inst != inst_id:
            continue
        mine = sorted(wids & here)
        if not mine:
            continue
        works = [full_work[w] for w in mine]
        years = [w["year"] for w in works if isinstance(w["year"], int)]
        topics: Counter[str] = Counter(w["primary_topic"] for w in works if w["primary_topic"])
        per_year: Counter[str] = Counter(
            str(w["year"]) for w in works if isinstance(w["year"], int)
        )
        experts.append(
            {
                "author_id": aid,
                "first_year": min(years) if years else None,
                "h_index": None,
                "in_atlas_index": aid in indexed,
                "last_year": max(years) if years else None,
                "name": names.get(aid, ""),
                "plastic_citations": None,
                "plastic_works_count": None,
                "topics": [
                    [name, count]
                    for name, count in sorted(topics.items(), key=lambda kv: (-kv[1], kv[0]))[
                        :TOP_TOPICS
                    ]
                ],
                "works_at_institution": len(mine),
                "years": dict(sorted(per_year.items())),
            }
        )
    experts.sort(key=lambda e: (-e["works_at_institution"], e["name"], e["author_id"]))
    return experts


def _author_files(
    authors: Sequence[Mapping[str, Any]],
    full_work: Mapping[str, Mapping[str, Any]],
    rows_by_work: Mapping[str, Sequence[Mapping[str, Any]]],
    work_authors: Mapping[str, Sequence[tuple[str | None, str]]],
    inst_name: Mapping[str, str],
    *,
    author_metrics: Mapping[str, Mapping[str, Any]] | None = None,
    current_year: int | None = None,
) -> dict[str, dict[str, Any]]:
    """One reference-layout author file per indexed author, with the author's region works.

    ``affiliation_history`` lists the region institutions the author is recorded with, with years.
    """
    files: dict[str, dict[str, Any]] = {}
    author_metrics = author_metrics or {}
    current_year = current_year or datetime.now(UTC).year
    for row in authors:
        aid = row["author_id"]
        inst_years: defaultdict[str, set[int]] = defaultdict(set)
        for wid in row["work_ids"]:
            year = full_work[wid]["year"]
            for r in rows_by_work[wid]:
                inst = _text(r.get("institution_id"))
                if (
                    _text(r.get("author_id")) == aid
                    and inst in inst_name
                    and isinstance(year, int)
                    and not isinstance(year, bool)
                ):
                    inst_years[inst].add(year)
        ordered_works = sorted(
            row["work_ids"],
            key=lambda w: (-(full_work[w]["year"] or 0), full_work[w]["title"], w),
        )
        works = []
        for wid in ordered_works:
            work = {
                k: v
                for k, v in full_work[wid].items()
                if k in AUTHOR_FILE_WORK_KEYS
                and (v is not None or k in AUTHOR_FILE_WORK_REQUIRED_KEYS)
            }
            work["author_count"] = len(work_authors[wid])
            work["authors"] = [{"id": a, "name": n} for a, n in work_authors[wid] if a]
            work["author_institution_ids"] = sorted(
                {
                    _text(r.get("institution_id"))
                    for r in rows_by_work[wid]
                    if _text(r.get("author_id")) == aid
                }
                - {None}
            )
            assert AUTHOR_FILE_WORK_REQUIRED_KEYS <= set(work) <= AUTHOR_FILE_WORK_KEYS, (
                "author work keys drifted"
            )
            works.append(work)
        history = [
            {"id": inst, "name": inst_name[inst], "years": sorted(inst_years[inst])}
            for inst in sorted(inst_years, key=lambda i: (inst_name[i], i))
        ]
        metrics = author_metrics.get(aid, {})
        counts = metrics.get("counts_by_year") or []
        citations = (
            {
                entry["year"]: entry["cited_by_count"]
                for entry in counts
                if isinstance(entry, Mapping)
                and isinstance(entry.get("year"), int)
                and not isinstance(entry.get("year"), bool)
                and isinstance(entry.get("cited_by_count"), int)
                and not isinstance(entry.get("cited_by_count"), bool)
                and entry["cited_by_count"] >= 0
            }
            if isinstance(counts, list)
            else {}
        )
        first_year = metrics.get("first_pub_year", row.get("first_year"))
        if not isinstance(first_year, int) or isinstance(first_year, bool):
            first_year = None
        citations_by_year = expert_metrics.citations_by_year(
            {
                "cites_by_year": citations,
                "plastic_by_year": None,
                "first_pub_year": first_year,
            },
            current_year,
        )
        author = {
            **row,
            "affiliation_history": history,
            "citations_by_year": citations_by_year,
        }
        assert set(author) == AUTHOR_FILE_KEYS, "author file keys drifted"
        files[aid] = {"author": author, "schema_version": SCHEMA_VERSION, "works": works}
    return files


def _index_authors(
    included: Sequence[str],
    region_iso: str,
    works_by_id: Mapping[str, Mapping[str, Any]],
    names: Mapping[str, str],
    rows_by_work: Mapping[str, list[Mapping[str, Any]]],
    *,
    author_metrics: Mapping[str, Mapping[str, Any]] | None = None,
    raw: Mapping[str, RawWorkFields] | None = None,
) -> list[dict[str, Any]]:
    """Region authors on included works, with all their included works and institutions."""
    selected_author_ids = region_export_author_ids(included, region_iso, rows_by_work)
    work_ids: defaultdict[str, set[str]] = defaultdict(set)
    inst_ids: defaultdict[str, set[str]] = defaultdict(set)
    in_region: set[str] = set()
    orcid: dict[str, str] = {}
    years: defaultdict[str, list[int]] = defaultdict(list)
    for wid in included:
        year = works_by_id[wid].get("publication_year")
        for row in rows_by_work[wid]:
            aid = _text(row.get("author_id"))
            if not aid:
                continue
            work_ids[aid].add(wid)
            if author_has_region_affiliation(row, region_iso):
                in_region.add(aid)
            inst = _text(row.get("institution_id"))
            if inst:
                inst_ids[aid].add(inst)
            if _text(row.get("author_orcid")):
                orcid.setdefault(aid, _text(row.get("author_orcid")))
        if isinstance(year, int):
            for aid in {_text(r.get("author_id")) for r in rows_by_work[wid]} - {None}:
                years[aid].append(year)
    authors = []
    author_metrics = author_metrics or {}
    raw = raw or {}
    current_year = datetime.now(UTC).year
    plastic_by_year: dict[str, dict[int, int]] = {}
    for aid in work_ids.keys() & in_region:
        if len(work_ids[aid]) < MIN_AUTHOR_WORKS:
            continue
        yearly: defaultdict[int, int] = defaultdict(int)
        for wid in work_ids[aid]:
            for year, count in raw.get(wid, RawWorkFields()).cited_by_year:
                yearly[year] += count
        plastic_by_year[aid] = dict(yearly)
    rising = expert_metrics.rising_scores(plastic_by_year, current_year)
    for aid in sorted(selected_author_ids):
        ys = years.get(aid, [])
        first = min(ys) if ys else None
        citation_counts = [works_by_id[wid].get("cited_by_count") for wid in work_ids[aid]]
        plastic_citations = sum(
            value
            for value in citation_counts
            if isinstance(value, int) and not isinstance(value, bool)
        )
        metrics = author_metrics.get(aid, {})
        career_year = metrics.get("first_pub_year")
        if not isinstance(career_year, int) or isinstance(career_year, bool):
            career_year = None
        h_index = metrics.get("h_index")
        rising_score, rising_pct = rising.get(aid, (None, None))
        authors.append(
            {
                "author_id": aid,
                "ca_plastic_works_count": None,
                "ca_works_count": None,
                "cited_by_count": metrics.get("cited_by_count"),
                "current_in_ca": None,
                "domain_tags": [],
                "early_career": (
                    current_year - career_year <= expert_metrics.EARLY_CAREER_YEARS
                    if career_year is not None
                    else None
                ),
                "first_pub_year": career_year,
                "first_year": first,
                "h_index": h_index,
                "institution_ids": sorted(inst_ids.get(aid, set())),
                "last_ca_year": None,
                "last_year": max(ys) if ys else None,
                "m_quotient": expert_metrics.m_quotient(h_index, career_year, current_year),
                "name": names.get(aid, ""),
                "orcid": orcid.get(aid),
                "plastic_basis": None,
                "plastic_citations": plastic_citations,
                "plastic_works_count": len(work_ids[aid]),
                "primary_affiliations": None,
                "rising_pct": rising_pct,
                "rising_score": rising_score,
                "work_count": len(work_ids[aid]),
                "work_ids": sorted(work_ids[aid]),
            }
        )
    return authors


def region_export_author_ids(
    included: Iterable[str],
    region_iso: str,
    rows_by_work: Mapping[str, Sequence[Mapping[str, Any]]],
) -> set[str]:
    """IDs that receive region author files: two region works plus a regional affiliation."""
    counts: defaultdict[str, set[str]] = defaultdict(set)
    in_region: set[str] = set()
    for work_id in included:
        for row in rows_by_work.get(work_id, ()):
            author_id = _text(row.get("author_id"))
            if not author_id:
                continue
            counts[author_id].add(work_id)
            if author_has_region_affiliation(row, region_iso):
                in_region.add(author_id)
    return {
        author_id
        for author_id in counts.keys() & in_region
        if len(counts[author_id]) >= MIN_AUTHOR_WORKS
    }


def author_has_region_affiliation(row: Mapping[str, Any], region_iso: str) -> bool:
    """Whether an authorship shows an affiliation in the region."""
    return _country(row.get("institution_country")) == region_iso or region_iso in {
        code for value in row.get("author_countries") or [] if (code := _country(value))
    }


def partition_region_author_ids(
    partition_dir: str | Path,
    region_codes: Mapping[str, set[str]],
    *,
    author_filter: set[str] | None = None,
) -> dict[str, set[str]]:
    """Stream projected authorships once and apply the export author-file rule per region."""
    folder = Path(partition_dir)
    code_slugs: defaultdict[str, set[str]] = defaultdict(set)
    for slug, codes in region_codes.items():
        for code in codes:
            code_slugs[code.upper()].add(slug)
    work_codes: defaultdict[str, set[str]] = defaultdict(set)
    regions_file = pq.ParquetFile(folder / "work_regions.parquet")
    for batch in regions_file.iter_batches(columns=["work_id", "region_kind", "region_code"]):
        for row in batch.to_pylist():
            if row["region_kind"] == "country":
                code = str(row["region_code"]).upper()
                if code in code_slugs:
                    work_codes[row["work_id"]].add(code)
    counts: defaultdict[tuple[str, str], set[str]] = defaultdict(set)
    affiliated: set[tuple[str, str]] = set()
    authorships = pq.ParquetFile(folder / "authorships.parquet")
    columns = ["work_id", "author_id", "institution_country", "author_countries"]
    for batch in authorships.iter_batches(columns=columns, batch_size=8192):
        for row in batch.to_pylist():
            author_id = _text(row.get("author_id"))
            work_id = row.get("work_id")
            if not author_id or (author_filter is not None and author_id not in author_filter):
                continue
            for code in work_codes.get(work_id, ()):
                key = (code, author_id)
                if len(counts[key]) < MIN_AUTHOR_WORKS:
                    counts[key].add(work_id)
                if author_has_region_affiliation(row, code):
                    affiliated.add(key)
    result = {slug: set() for slug in region_codes}
    for (code, author_id), works in counts.items():
        if len(works) >= MIN_AUTHOR_WORKS and (code, author_id) in affiliated:
            for slug in code_slugs[code]:
                result[slug].add(author_id)
    return result


def _read_region_author_metrics(path: str | Path) -> dict[str, dict[str, Any]]:
    """Read valid author metric rows; an absent cache leaves career metrics null."""
    source = Path(path)
    if not source.is_file():
        return {}
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, Mapping) or payload.get("schema") not in {
        "region-author-metrics-v1",
        "region-author-metrics-v2",
    }:
        return {}
    authors = payload.get("authors")
    if not isinstance(authors, Mapping):
        return {}
    valid: dict[str, dict[str, Any]] = {}
    for author_id, row in authors.items():
        if not isinstance(author_id, str) or not isinstance(row, Mapping):
            continue
        valid[author_id] = {
            key: value if isinstance(value, int) and not isinstance(value, bool) else None
            for key, value in (
                ("h_index", row.get("h_index")),
                ("cited_by_count", row.get("cited_by_count")),
            )
        }
        counts = row.get("counts_by_year")
        if isinstance(counts, list):
            valid[author_id]["counts_by_year"] = [
                {"year": item["year"], "cited_by_count": item["cited_by_count"]}
                for item in counts
                if isinstance(item, Mapping)
                and isinstance(item.get("year"), int)
                and not isinstance(item.get("year"), bool)
                and isinstance(item.get("cited_by_count"), int)
                and not isinstance(item.get("cited_by_count"), bool)
                and item["year"] >= 0
                and item["cited_by_count"] >= 0
            ]
        career_year = (
            row.get("first_pub_year")
            if payload.get("schema") == "region-author-metrics-v2"
            else None
        )
        career_date = row.get("career_fetched_at")
        if (
            isinstance(career_year, int)
            and not isinstance(career_year, bool)
            and isinstance(career_date, str)
        ):
            valid[author_id]["first_pub_year"] = career_year
    return valid


def write_export(out_dir: str | Path, export: RegionExport) -> dict[str, int]:
    """Write every payload; remove stale institution_works files. Returns ``{relpath: bytes}``."""
    folder = Path(out_dir)
    written: dict[str, int] = {}
    for rel, payload in export.files().items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        data = encode(payload)
        target.write_bytes(data)
        written[rel] = len(data)
    for name in ("institution_works", AUTHOR_FILES_FOLDER):
        sub = folder / name
        if sub.is_dir():
            for stale in sub.glob("*.json"):
                if f"{name}/{stale.name}" not in written:
                    stale.unlink()
    return written


def existing_generated_at(out_dir: str | Path) -> str | None:
    """The committed ``generated_at``, reused so that rebuilds are byte-identical."""
    path = Path(out_dir) / "institutions.json"
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get("generated_at")
    except (OSError, ValueError, AttributeError):
        return None
    return value if isinstance(value, str) else None


def compare_export(out_dir: str | Path, export: RegionExport) -> list[str]:
    """Problems where the committed files differ from a rebuild (missing, changed or stale)."""
    folder = Path(out_dir)
    problems: list[str] = []
    expected = export.files()
    for rel, payload in expected.items():
        path = folder / rel
        if not path.is_file():
            problems.append(f"missing {rel}")
        elif path.read_bytes() != encode(payload):
            problems.append(f"stale {rel}")
    for name in ("institution_works", AUTHOR_FILES_FOLDER):
        sub = folder / name
        if sub.is_dir():
            for stale in sorted(sub.glob("*.json")):
                if f"{name}/{stale.name}" not in expected:
                    problems.append(f"unexpected {name}/{stale.name}")
    return problems


def validate_structure(out_dir: str | Path) -> list[str]:
    """Key sets, schema_version, id uniqueness and cross-file references of committed payloads."""
    folder = Path(out_dir)
    problems: list[str] = []
    try:
        inst_payload = json.loads((folder / "institutions.json").read_text(encoding="utf-8"))
        index_payload = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return [f"cannot read institutions.json or index.json: {error}"]
    if set(inst_payload) - TOP_LEVEL_EXTRA_KEYS != INSTITUTIONS_FILE_KEYS:
        problems.append("institutions.json top-level keys differ from the reference layout")
    if set(index_payload) - TOP_LEVEL_EXTRA_KEYS != INDEX_FILE_KEYS:
        problems.append("index.json top-level keys differ from the reference layout")
    if inst_payload.get("schema_version") != SCHEMA_VERSION:
        problems.append("institutions.json schema_version differs")
    ids = [row.get("inst_id") for row in inst_payload.get("institutions", [])]
    if len(ids) != len(set(ids)):
        problems.append("institutions.json repeats an inst_id")
    for row in inst_payload.get("institutions", []):
        if set(row) != INSTITUTION_KEYS:
            inst_id = row.get("inst_id")
            problems.append(f"institution {inst_id} keys differ from the reference layout")
            break
        if any(set(e) != TOP_EXPERT_KEYS for e in row["top_experts"]):
            problems.append(f"institution {row.get('inst_id')} top_experts keys differ")
            break
    detail_path = folder / WORKS_DETAIL_FILE
    if detail_path.is_file():
        detail = json.loads(detail_path.read_text(encoding="utf-8"))
        if (
            set(detail) != {"schema_version", "works"}
            or detail.get("schema_version") != SCHEMA_VERSION
        ):
            problems.append("works_detail.json top-level keys or schema_version differ")
        for row in detail.get("works", []):
            if set(row) != WORKS_DETAIL_ROW_KEYS:
                problems.append(f"works_detail row {row.get('work_id')} keys differ")
                break
    else:
        problems.append(f"missing {WORKS_DETAIL_FILE}")
    work_ids = {w.get("work_id") for w in index_payload.get("works", [])}
    abstracts_path = folder / ABSTRACTS_FILE
    if abstracts_path.is_file():
        abstracts = json.loads(abstracts_path.read_text(encoding="utf-8"))
        if (
            set(abstracts) != {"schema_version", "abstracts"}
            or abstracts.get("schema_version") != SCHEMA_VERSION
        ):
            problems.append(f"{ABSTRACTS_FILE} top-level keys or schema_version differ")
        elif not set(abstracts["abstracts"]) <= work_ids:
            problems.append(f"{ABSTRACTS_FILE} names works that index.json does not list")
    else:
        problems.append(f"missing {ABSTRACTS_FILE}")
    for row in index_payload.get("works", []):
        if set(row) != INDEX_WORK_KEYS or row.get("screening_status") != SCREENING_STATUS:
            problems.append(f"index work {row.get('work_id')} keys or screening_status differ")
            break
    for row in index_payload.get("authors", []):
        if set(row) != INDEX_AUTHOR_KEYS:
            author_id = row.get("author_id")
            problems.append(f"index author {author_id} keys differ from the reference layout")
            break
    works_folder = folder / "institution_works"
    files = sorted(works_folder.glob("*.json")) if works_folder.is_dir() else []
    if {p.stem for p in files} != set(ids):
        problems.append("institution_works files do not match institutions.json")
    author_folder = folder / AUTHOR_FILES_FOLDER
    author_files = sorted(author_folder.glob("*.json")) if author_folder.is_dir() else []
    indexed = {a.get("author_id") for a in index_payload.get("authors", [])}
    if {p.stem for p in author_files} != indexed:
        problems.append("authors files do not match index.json authors")
    for path in author_files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if set(payload) != AUTHOR_FILE_TOP_KEYS or set(payload["author"]) != AUTHOR_FILE_KEYS:
            problems.append(f"authors/{path.name} keys differ from the reference layout")
            continue
        if any(
            not AUTHOR_FILE_WORK_REQUIRED_KEYS <= set(w) <= AUTHOR_FILE_WORK_KEYS
            for w in payload["works"]
        ):
            problems.append(f"authors/{path.name} work keys differ from the reference layout")
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if set(payload) != INSTITUTION_WORKS_FILE_KEYS:
            problems.append(f"{path.name} top-level keys differ from the reference layout")
            continue
        if set(payload["institution"]) != INSTITUTION_WORKS_INSTITUTION_KEYS:
            problems.append(f"{path.name} institution keys differ from the reference layout")
        if any(set(e) != EXPERT_KEYS for e in payload["experts"]):
            problems.append(f"{path.name} expert keys differ from the reference layout")
        if any(e["in_atlas_index"] != (e["author_id"] in indexed) for e in payload["experts"]):
            problems.append(f"{path.name} in_atlas_index disagrees with the author files")
        for work in payload["works"]:
            if set(work) != FULL_WORK_KEYS or work["work_id"] not in work_ids:
                problems.append(
                    f"{path.name} work {work.get('work_id')} keys or index reference differ"
                )
                break
    return problems
