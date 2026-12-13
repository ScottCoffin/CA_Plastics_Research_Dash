"""Build deterministic Evidence, Authors and Institutions views for aggregate scopes."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from atlas.build import region_export
from atlas.build.bundle import FACET_ORDER, work_labels
from atlas.build.scope_payloads import _pack_posting
from atlas.ingest import abstract_qc, global_partition
from atlas.regions.continents import CONTINENT_SLUGS, continent_for

SCOPES = ("world", "africa", "asia", "europe", "north-america", "south-america", "oceania")
SCOPE_NAMES = {
    "world": "World",
    "africa": "Africa",
    "asia": "Asia",
    "europe": "Europe",
    "north-america": "North America",
    "south-america": "South America",
    "oceania": "Oceania",
}
PARTITION_SIZE = 25_000
# Titles are on demand but large (~110 bytes each): a quarter partition keeps every titles file
# under the 2 MB raw / 500 KB gzip per-request budget; four title partitions nest in one
# core partition.
TITLES_PER_PARTITION = 4
EVIDENCE_PAGE_SIZE = 100
AUTHOR_PAGE_SIZE = 36
INSTITUTION_PAGE_SIZE = 16
SUMMARY_LIMIT = 150_000
AUTHOR_INDEX_POINTER_LIMIT = 100_000
_OPTIONAL = {
    "works": (
        "work_id",
        "title",
        "doi",
        "pmid",
        "publication_year",
        "publication_date",
        "type",
        "cited_by_count",
        "primary_topic_name",
    ),
    "work_regions": ("work_id", "region_kind", "region_code"),
    "authorships": (
        "work_id",
        "author_position",
        "author_id",
        "author_name",
        "author_orcid",
        "institution_id",
        "institution_name",
        "institution_ror",
        "institution_country",
        "institution_type",
    ),
    "institutions": (
        "institution_id",
        "display_name",
        "ror",
        "country_code",
        "type",
        "works_n",
        "authors_n",
        "first_year",
        "last_year",
    ),
}


def _json(value: Any) -> bytes:
    return (
        json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False
        )
        + "\n"
    ).encode("utf-8")


def _read(path: Path, table: str) -> list[dict[str, Any]]:
    names = set(pq.read_schema(path).names)
    columns = [key for key in _OPTIONAL[table] if key in names]
    return pq.read_table(path, columns=columns).to_pylist()


def _name_key(value: str | None) -> tuple[str, str, str]:
    text = value or ""
    folded = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in folded if not unicodedata.combining(ch)), folded, text


def _year(row: dict[str, Any]) -> int | None:
    value = row.get("publication_year")
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _bounded_counts(values: dict[str, int]) -> dict[str, Any]:
    """Keep summary facet counts useful while bounding their serialized size."""
    ordered = sorted(values.items(), key=lambda item: (-item[1], item[0]))
    top = ordered[:100]
    return {
        "values": [{"label": label, "count": count} for label, count in top],
        "otherCount": sum(count for _, count in ordered[100:]),
        "distinct": len(ordered),
    }


def _membership(scope: str, works: list[dict], region_rows: list[dict]) -> list[str]:
    ids = {str(row["work_id"]) for row in works if row.get("work_id")}
    if scope == "world":
        return sorted(ids)
    if scope not in SCOPES:
        raise ValueError(f"Unknown scope: {scope}")
    continent = next((name for name, slug in CONTINENT_SLUGS.items() if slug == scope), None)
    members = set()
    for row in region_rows:
        if row.get("region_kind") != "country" or not row.get("work_id"):
            continue
        if continent_for(row.get("region_code")) == continent and str(row["work_id"]) in ids:
            members.add(str(row["work_id"]))
    return sorted(members)


def _membership_bytes(scope: str, work_ids: list[str]) -> bytes:
    version = hashlib.sha256(_json(work_ids)).hexdigest()
    return _json(
        {
            "schema": "scope-membership-v1",
            "scope": scope,
            "membershipVersion": version,
            "workIds": work_ids,
            "authorBasis": "affiliation-rows",
        }
    )


def _heatmap_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Count distinct works in the two unfiltered heatmap grids."""
    matrix: dict[tuple[str, str], set[str]] = defaultdict(set)
    years: dict[tuple[str, str], set[str]] = defaultdict(set)
    known_years = [row["year"] for row in rows if row.get("year") is not None]
    for row in rows:
        topics = {tag for tag in row.get("domain_tags", []) if not tag.startswith("matrix:")}
        matrices = {tag for tag in row.get("facet_tags", []) if tag.startswith("matrix:")}
        columns = matrices or {"__no_matrix__"}
        year = row.get("year")
        for topic in topics:
            for column in columns:
                matrix[(topic, column)].add(row["work_id"])
            if year is not None:
                years[(topic, str(year // 5 * 5))].add(row["work_id"])

    def pack(counts: dict[tuple[str, str], set[str]]) -> list[list[Any]]:
        return [[*key, len(ids)] for key, ids in sorted(counts.items())]

    return {
        "schema": "evidence-heatmap-v1",
        "count": len(rows),
        "yearRange": [min(known_years), max(known_years)] if known_years else [],
        "topics": sorted(
            {
                tag
                for row in rows
                for tag in row.get("domain_tags", [])
                if not tag.startswith("matrix:")
            }
        ),
        "matrices": sorted(
            {tag for row in rows for tag in row.get("facet_tags", []) if tag.startswith("matrix:")}
        ),
        "matrix": pack(matrix),
        "year": pack(years),
    }


def _build_evidence(
    works: list[dict], author_rows_by_work: dict[str, list[dict]], partition_size: int
) -> tuple[dict[Path, bytes], dict[str, dict]]:
    works = sorted(works, key=lambda row: str(row.get("work_id") or ""))
    ids = [str(row["work_id"]) for row in works]
    journals = sorted({str(row["journal"]) for row in works if row.get("journal")}, key=_name_key)
    types = sorted({str(row["type"]) for row in works if row.get("type")})
    tags = sorted(
        {
            str(tag)
            for row in works
            for field in ("domain_tags", "facet_tags")
            for tag in row.get(field) or []
            if tag
        },
        key=_name_key,
    )
    lists = {
        "journal": journals,
        "type": types,
        "tag": tags,
        "first_seen": [],
    }
    journal_ord = {value: index for index, value in enumerate(journals)}
    type_ord = {value: index for index, value in enumerate(types)}
    tag_ord = {value: index for index, value in enumerate(tags)}
    dates = [str(row.get("publication_date") or "") for row in works]
    ordered_positions = sorted(
        range(len(works)),
        key=lambda pos: (
            not dates[pos],
            tuple(-int(part) for part in dates[pos].split("-")) if dates[pos] else (),
            ids[pos],
        ),
    )
    ranks = [0] * len(works)
    for rank, pos in enumerate(ordered_positions):
        ranks[pos] = rank
    fields = {
        "work_id": ids,
        "year": [_year(row) for row in works],
        "pub_date": [int(date.replace("-", "")) if date else None for date in dates],
        "cited_by_count": [int(row.get("cited_by_count") or 0) for row in works],
        "author_count": [
            len(
                {
                    r.get("author_id")
                    for r in author_rows_by_work.get(ids[i], [])
                    if r.get("author_id")
                }
            )
            for i in range(len(works))
        ],
        "journal": [journal_ord.get(row.get("journal"), -1) for row in works],
        "type": [type_ord.get(row.get("type"), -1) for row in works],
        "first_seen": [-1] * len(works),
        "flags": [0] * len(works),
        "facet_tags": [
            sorted({tag_ord[str(tag)] for tag in row.get("facet_tags") or [] if tag})
            for row in works
        ],
        "domain_tags": [
            sorted(
                {
                    tag_ord[str(tag)]
                    for tag in row.get("domain_tags") or []
                    if tag and str(tag) in tag_ord
                }
            )
            for row in works
        ],
        "rank": ranks,
    }
    generation = hashlib.sha256(_json({"ids": ids, "fields": fields})).hexdigest()[:16]
    bundle_version = hashlib.sha256(_json({"lists": lists, "generation": generation})).hexdigest()[
        :16
    ]
    count = len(works)
    detail_pages = max(1, (count + EVIDENCE_PAGE_SIZE - 1) // EVIDENCE_PAGE_SIZE)
    manifest_partitions = []
    title_partitions: list[dict[str, int]] = []
    files: dict[Path, bytes] = {}
    facets = (*FACET_ORDER, "journal")
    facet_value_labels: dict[str, set[str]] = {facet: set() for facet in facets}
    facet_totals: dict[str, Counter[str]] = {facet: Counter() for facet in facets}
    raw_facet_partitions: list[tuple[int, int, dict[str, dict[str, list[int]]]]] = []
    omitted_facets = {"plastic", "ca_led", "oa"}
    for start in range(0, count, partition_size):
        end = min(count, start + partition_size)
        key = f"{start:06d}-{end:06d}.json"
        part = {name: values[start:end] for name, values in fields.items()}
        files[Path(f"evidence_bundle/{bundle_version}/core/{key}")] = _json(
            {"schema": "evidence-core-partition-v1", "start": start, "end": end, **part}
        )
        manifest_partitions.append(
            {"start": start, "end": end, "file": f"evidence_bundle/{bundle_version}/core/{key}"}
        )
        scoped_institutions = {}
        facet_works = []
        for row in works[start:end]:
            wid = str(row["work_id"])
            institution_ids = sorted(
                {
                    str(authorship["institution_id"])
                    for authorship in author_rows_by_work.get(wid, [])
                    if authorship.get("institution_id")
                }
            )
            for authorship in author_rows_by_work.get(wid, []):
                inst_id = authorship.get("institution_id")
                if inst_id:
                    scoped_institutions.setdefault(
                        str(inst_id),
                        {
                            "name": authorship.get("institution_name") or str(inst_id),
                            "atlas_type": authorship.get("institution_type") or "other",
                        },
                    )
            facet_works.append(
                {
                    "work_id": wid,
                    "year": _year(row),
                    "type": row.get("type"),
                    "domain_tags": sorted(
                        {str(tag) for tag in row.get("domain_tags") or [] if tag}
                    ),
                    "journal": row.get("journal"),
                    "institution_ids": institution_ids,
                }
            )
        label_ordinals: dict[str, dict[str, list[int]]] = {
            facet: {} for facet in facet_value_labels
        }
        for local, item in enumerate(facet_works):
            for facet, labels in work_labels(item, scoped_institutions, None).items():
                if facet in omitted_facets:
                    continue
                for label in labels:
                    label = str(label)
                    facet_value_labels[facet].add(label)
                    facet_totals[facet][label] += 1
                    label_ordinals[facet].setdefault(label, []).append(local)
            journal = item.get("journal")
            if journal:
                label = str(journal)
                facet_value_labels["journal"].add(label)
                facet_totals["journal"][label] += 1
                label_ordinals["journal"].setdefault(label, []).append(local)
        raw_facet_partitions.append((start, end, label_ordinals))
        title_size = -(-(end - start) // TITLES_PER_PARTITION)
        for title_start in range(start, end, title_size):
            title_end = min(end, title_start + title_size)
            title_partitions.append({"start": title_start, "end": title_end})
            files[
                Path(
                    f"evidence_bundle/{bundle_version}/titles/"
                    f"{title_start:06d}-{title_end:06d}.json"
                )
            ] = _json(
                {
                    "schema": "evidence-titles-partition-v1",
                    "start": title_start,
                    "end": title_end,
                    "titles": [row.get("title") or "" for row in works[title_start:title_end]],
                }
            )
    manifest = {
        "schema": "evidence-core-manifest-v1",
        "count": count,
        "partitionSize": partition_size,
        "partitions": manifest_partitions,
        "generation": generation,
        "bundleVersion": bundle_version,
        "heatmap": "evidence_heatmap.json",
    }
    files[Path("evidence_manifest.json")] = _json(manifest)
    files[Path("evidence_core.json")] = _json(
        {
            "schema": "evidence-core-v1",
            "count": count,
            "detailPageSize": EVIDENCE_PAGE_SIZE,
            "detailPages": detail_pages,
            "lists": lists,
            "generation": generation,
            "bundleVersion": bundle_version,
            "manifest": "evidence_manifest.json",
            "partitionSize": partition_size,
        }
    )
    facet_value_ids: dict[str, dict[str, int]] = {}
    facet_tables = {}
    for facet, labels in facet_value_labels.items():
        if facet in omitted_facets or len(labels) <= 1:
            continue
        ordered = sorted(labels)
        facet_value_ids[facet] = {label: index for index, label in enumerate(ordered)}
        facet_tables[facet] = [{"id": index, "label": label} for index, label in enumerate(ordered)]
    facet_partitions = []
    for start, end, local_postings in raw_facet_partitions:
        partition_name = f"{start:06d}-{end:06d}"
        relative = f"evidence_bundle/{bundle_version}/facets/{partition_name}.json"
        encoded = {}
        for facet, labels in facet_value_ids.items():
            postings = {
                str(labels[label]): _pack_posting(ordinals)
                for label, ordinals in local_postings.get(facet, {}).items()
            }
            encoded[facet] = postings
        files[Path(relative)] = _json(
            {
                "schema": "evidence-facet-postings-v1",
                "start": start,
                "end": end,
                "postings": encoded,
            }
        )
        facet_partitions.append({"start": start, "end": end, "file": relative})
    facets = {
        "schema": "evidence-facets-manifest-v1",
        "encoding": "posting-leb128-v1",
        "count": count,
        "partitionSize": partition_size,
        "values": facet_tables,
        "partitions": facet_partitions,
    }
    files[Path(f"evidence_bundle/{bundle_version}/facets.json")] = _json(facets)
    evidence_facet_counts = _json(
        {
            "schema": "evidence-facet-counts-v1",
            "facets": {
                facet: {
                    **_bounded_counts(dict(facet_totals[facet])),
                    "distinct": len(facet_value_labels[facet]),
                }
                for facet in FACET_ORDER
                if facet in facet_value_ids
            },
        }
    )
    if len(evidence_facet_counts) > SUMMARY_LIMIT:
        raise ValueError(f"evidence_facet_counts.json exceeds {SUMMARY_LIMIT:,} bytes")
    files[Path("evidence_facet_counts.json")] = evidence_facet_counts
    files[Path(f"evidence_bundle/{bundle_version}/titles.json")] = _json(
        {
            "schema": "evidence-titles-v1",
            "count": count,
            "partitionSize": -(-partition_size // TITLES_PER_PARTITION),
            "partitions": [
                {
                    "start": p["start"],
                    "end": p["end"],
                    "file": (
                        f"evidence_bundle/{bundle_version}/titles/"
                        f"{p['start']:06d}-{p['end']:06d}.json"
                    ),
                }
                for p in title_partitions
            ],
        }
    )
    source_rows = [
        {
            "work_id": ids[i],
            "year": fields["year"][i],
            "domain_tags": [tags[index] for index in fields["domain_tags"][i]],
            "facet_tags": [tags[index] for index in fields["facet_tags"][i]],
        }
        for i in range(count)
    ]
    partition_rows = []
    for part in manifest_partitions:
        payload = json.loads(files[Path(part["file"])])
        for i, work_id in enumerate(payload["work_id"]):
            partition_rows.append(
                {
                    "work_id": work_id,
                    "year": payload["year"][i],
                    "domain_tags": [tags[index] for index in payload["domain_tags"][i]],
                    "facet_tags": [tags[index] for index in payload["facet_tags"][i]],
                }
            )
    summary = _heatmap_summary(source_rows)
    if summary != _heatmap_summary(partition_rows):
        raise ValueError("evidence heatmap counts differ from partitions")
    summary["generation"] = generation
    files[Path("evidence_heatmap.json")] = _json(summary)
    details = []
    shared: dict[str, dict] = {}
    by_id = {str(row["work_id"]): row for row in works}
    for work_id in (ids[pos] for pos in ordered_positions):
        source = by_id[work_id]
        authors = []
        author_ids = []
        seen = set()
        for author in sorted(
            author_rows_by_work.get(work_id, []),
            key=lambda r: (
                r.get("author_position") is None,
                r.get("author_position") or 0,
                str(r.get("author_id") or ""),
            ),
        ):
            aid = author.get("author_id")
            if aid and aid not in seen:
                seen.add(aid)
                author_ids.append(str(aid))
                authors.append(author.get("author_name") or "")
        detail = {"work_id": work_id}
        if source.get("title"):
            detail["title"] = source["title"]
        if authors:
            detail["authors"] = authors
        if author_ids:
            detail["author_ids"] = author_ids
        if source.get("doi"):
            detail["doi"] = source["doi"]
        details.append(detail)
        shared[work_id] = {
            key: value
            for key, value in {
                "work_id": work_id,
                "title": source.get("title"),
                "doi": source.get("doi"),
                "authors": authors,
                "author_ids": author_ids,
                "publication_date": source.get("publication_date"),
                "publication_year": _year(source),
                "cited_by_count": source.get("cited_by_count"),
                "type": source.get("type"),
            }.items()
            if value not in (None, "", [])
        }
    for page in range(detail_pages):
        rows = details[page * EVIDENCE_PAGE_SIZE : (page + 1) * EVIDENCE_PAGE_SIZE]
        files[Path(f"evidence_detail/{page + 1}.json")] = _json(
            {"schema": "evidence-detail-v1", "page": page + 1, "rows": rows}
        )
    return files, shared


def _build_authors(
    member_ids: set[str], works_by_id: dict[str, dict], authorships: list[dict], partition_size: int
) -> dict[Path, bytes]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    works_for_author: dict[str, set[str]] = defaultdict(set)
    name_by_id: dict[str, str] = {}
    institutions_by_author: dict[str, set[str]] = defaultdict(set)
    for row in authorships:
        wid, aid = row.get("work_id"), row.get("author_id")
        if wid not in member_ids or not aid:
            continue
        aid = str(aid)
        wid = str(wid)
        grouped[aid].append(row)
        works_for_author[aid].add(wid)
        name_by_id.setdefault(aid, str(row.get("author_name") or ""))
        if row.get("institution_id"):
            institutions_by_author[aid].add(str(row["institution_id"]))
    rows = []
    for aid, work_ids in works_for_author.items():
        selected = [works_by_id[wid] for wid in work_ids]
        years = sorted(y for row in selected if (y := _year(row)) is not None)
        citations = sum(int(row.get("cited_by_count") or 0) for row in selected)
        topics = Counter(
            str(row["primary_topic_name"]) for row in selected if row.get("primary_topic_name")
        )
        insts = sorted(institutions_by_author[aid])
        rows.append(
            {
                "author_id": aid,
                "name": name_by_id[aid],
                "work_count": len(work_ids),
                "cited_by_count": citations,
                "first_year": min(years) if years else None,
                "last_year": max(years) if years else None,
                "first_pub_year": min(years) if years else None,
                "institution_ids": insts,
                "primary_affiliations": [],
                "tags": sorted(topics, key=_name_key),
                "basis": "affiliation-rows",
                "recentCount": sum(1 for year in years if year >= (max(years) - 4)) if years else 0,
                "topicWeights": sorted(
                    topics.items(), key=lambda item: (-item[1], _name_key(item[0]))
                ),
                "matrixWeights": [],
            }
        )
    rows.sort(key=lambda row: (-row["work_count"], _name_key(row["name"]), row["author_id"]))
    postings: dict[str, dict[str, list[int]]] = {
        "tag": defaultdict(list),
        "institution": defaultdict(list),
        "institutionType": {},
        "oa": {},
        "now": {},
        "early": {},
        "caBasis": {},
    }
    years_bounds = []
    search = []
    for ordinal, row in enumerate(rows):
        for inst in row["institution_ids"]:
            postings["institution"][inst].append(ordinal)
        for tag in row["tags"]:
            postings["tag"][tag].append(ordinal)
        years_bounds.append([row["first_year"], row["last_year"]])
        search.append(
            [
                row["author_id"],
                row["name"],
                row["primary_affiliations"],
                None,
                row["work_count"],
                row["cited_by_count"],
            ]
        )
    counts = {
        "tag": {key: len(value) for key, value in sorted(postings["tag"].items())},
        "institution": {key: len(value) for key, value in sorted(postings["institution"].items())},
        "institutionType": {},
        "oa": {},
        "now": {},
        "early": {},
        "caBasis": {},
    }
    part_keys = []
    files = {}
    for start in range(0, len(rows), partition_size):
        end = min(len(rows), start + partition_size)
        key = f"{start:06d}-{end:06d}.json"
        part_keys.append({"start": start, "end": end, "file": f"authors_index/{key}"})
        p = {
            facet: {
                k: [n - start for n in vals if start <= n < end]
                for k, vals in data.items()
                if any(start <= n < end for n in vals)
            }
            for facet, data in postings.items()
        }
        files[Path(f"authors_index/{key}")] = _json(
            {
                "start": start,
                "end": end,
                "postings": p,
                "facetCounts": {
                    facet: {label: len(ordinals) for label, ordinals in values.items()}
                    for facet, values in p.items()
                },
                "years": years_bounds[start:end],
            }
        )
        files[Path(f"authors_search/{key}")] = _json(
            {"start": start, "end": end, "rows": search[start:end]}
        )
    pages = max(1, (len(rows) + AUTHOR_PAGE_SIZE - 1) // AUTHOR_PAGE_SIZE)
    for page in range(pages):
        files[Path(f"authors_pages/{page + 1}.json")] = _json(
            rows[page * AUTHOR_PAGE_SIZE : (page + 1) * AUTHOR_PAGE_SIZE]
        )
    index = {
        "schema": "authors-index-pointer-v1",
        "count": len(rows),
        "partitionSize": partition_size,
        "postings": {},
        "years": [],
        "partitions": part_keys,
    }
    summary = {
        "schema": 1,
        "count": len(rows),
        "pageSize": AUTHOR_PAGE_SIZE,
        "defaultSort": "work_count",
        "facetCounts": {facet: _bounded_counts(values) for facet, values in counts.items()},
        "top": [
            {key: row[key] for key in ("author_id", "name", "work_count", "cited_by_count")}
            for row in rows[:8]
        ],
        "partitions": part_keys,
    }
    index_pointer = _json(index)
    if len(index_pointer) > AUTHOR_INDEX_POINTER_LIMIT:
        raise ValueError(f"authors_index.json exceeds {AUTHOR_INDEX_POINTER_LIMIT:,} bytes")
    files[Path("authors_index.json")] = index_pointer
    files[Path("authors_search.json")] = _json(
        {
            "schema": 1,
            "deferred": True,
            "partitions": [
                {
                    "start": x["start"],
                    "end": x["end"],
                    "file": f"authors_search/{x['start']:06d}-{x['end']:06d}.json",
                }
                for x in part_keys
            ],
        }
    )
    summary_body = _json(summary)
    if len(summary_body) > SUMMARY_LIMIT:
        raise ValueError(f"authors_summary.json exceeds {SUMMARY_LIMIT:,} bytes")
    files[Path("authors_summary.json")] = summary_body
    return files


def _build_institutions(
    member_ids: set[str],
    works_by_id: dict[str, dict],
    authorships: list[dict],
    institutions: list[dict],
    partition_size: int,
) -> dict[Path, bytes]:
    meta = {str(row["institution_id"]): row for row in institutions if row.get("institution_id")}
    by_inst: dict[str, set[str]] = defaultdict(set)
    authors: dict[str, set[str]] = defaultdict(set)
    for row in authorships:
        wid, inst = row.get("work_id"), row.get("institution_id")
        if wid in member_ids and inst:
            by_inst[str(inst)].add(str(wid))
            if row.get("author_id"):
                authors[str(inst)].add(str(row["author_id"]))
    rows = []
    for inst_id, work_ids in by_inst.items():
        source = meta.get(inst_id, {})
        years = [_year(works_by_id[wid]) for wid in work_ids]
        valid = [year for year in years if year is not None]
        first, last = (min(valid), max(valid)) if valid else (None, None)
        name = str(
            source.get("display_name")
            or next(
                (
                    r.get("institution_name")
                    for r in authorships
                    if r.get("institution_id") == inst_id
                ),
                "",
            )
        )
        inst_type = (
            source.get("type")
            or next(
                (
                    r.get("institution_type")
                    for r in authorships
                    if r.get("institution_id") == inst_id
                ),
                None,
            )
            or "other"
        )
        inst = {
            "inst_id": inst_id,
            "name": name,
            "atlas_type": inst_type,
            "author_count": len(authors[inst_id]),
            "work_count": len(work_ids),
            "top_experts": [],
            "years": [first, last] if first is not None else [],
        }
        by_year = Counter(year for year in years if year is not None)
        topics = Counter(
            str(works_by_id[wid]["primary_topic_name"])
            for wid in work_ids
            if works_by_id[wid].get("primary_topic_name")
        )
        rows.append(
            {
                "institution": inst,
                "taggedCount": len(work_ids),
                "recentCount": sum(
                    value
                    for year, value in by_year.items()
                    if last is not None and year >= last - 4
                ),
                "firstYear": first,
                "series": [by_year[year] for year in range(first, last + 1)]
                if first is not None and last is not None
                else [],
                "topics": sorted(topics.items(), key=lambda item: (-item[1], _name_key(item[0]))),
            }
        )
    rows.sort(
        key=lambda row: (
            -row["taggedCount"],
            -row["recentCount"],
            _name_key(row["institution"]["name"]),
            row["institution"]["inst_id"],
        )
    )
    tags = sorted({tag for row in rows for tag, _ in row["topics"]}, key=_name_key)
    tag_ord = {tag: i for i, tag in enumerate(tags)}
    compact = []
    for row in rows:
        i = row["institution"]
        compact.append(
            [
                i["inst_id"],
                i["name"],
                i["atlas_type"],
                False,
                row["taggedCount"],
                row["recentCount"],
                [item for tag, count in row["topics"] for item in (tag_ord[tag], count)],
            ]
        )
    partitions = defaultdict(list)
    for row in compact:
        partitions[hashlib.sha256(row[0].encode()).hexdigest()[:2]].append(row)
    files = {}
    for key, values in sorted(partitions.items()):
        type_counts = Counter(row[2] for row in values)
        topic_counts_by_id: Counter[int] = Counter()
        for row in values:
            topic_counts_by_id.update(row[6][index] for index in range(0, len(row[6]), 2))
        files[Path(f"institutions_index/{key}.json")] = _json(
            {
                "hash": key,
                "rows": values,
                "facetCounts": {
                    "type": dict(sorted(type_counts.items())),
                    "topic": {
                        tags[tag_id]: count for tag_id, count in sorted(topic_counts_by_id.items())
                    },
                },
            }
        )
    pages = max(1, (len(rows) + INSTITUTION_PAGE_SIZE - 1) // INSTITUTION_PAGE_SIZE)
    for page in range(pages):
        files[Path(f"institutions_pages/{page + 1}.json")] = _json(
            rows[page * INSTITUTION_PAGE_SIZE : (page + 1) * INSTITUTION_PAGE_SIZE]
        )
    counts = Counter(row["institution"]["atlas_type"] for row in rows)
    topic_counts = Counter(tag for row in rows for tag, _ in row["topics"])
    summary = {
        "schema": 1,
        "count": len(rows),
        "pageSize": INSTITUTION_PAGE_SIZE,
        "facetCounts": {
            "type": _bounded_counts(dict(counts)),
            "topic": _bounded_counts(dict(topic_counts)),
            "continent": len(rows),
        },
        "hasLocations": False,
        "unscreened": True,
        "top": [
            {
                "inst_id": row["institution"]["inst_id"],
                "name": row["institution"]["name"],
                "count": row["taggedCount"],
            }
            for row in rows[:8]
        ],
        "partitions": sorted(partitions),
    }
    files[Path("institutions_index.json")] = _json(
        {"tags": tags, "rows": [], "partitions": sorted(partitions)}
    )
    summary_body = _json(summary)
    if len(summary_body) > SUMMARY_LIMIT:
        raise ValueError(f"institutions_summary.json exceeds {SUMMARY_LIMIT:,} bytes")
    files[Path("institutions_summary.json")] = summary_body
    return files


_TAG_CONFIG: tuple[Any, Any] | None = None
TAG_PARALLEL_MIN = 2_000


def _init_tag_worker(config_dir: Path) -> None:
    global _TAG_CONFIG
    _TAG_CONFIG = (
        region_export._load_yaml(config_dir / "queries.yml"),
        region_export._load_yaml(config_dir / "taxonomy.yml"),
    )


def _tag_chunk(
    items: list[tuple[tuple[str, bool], str, str | None, Any]],
) -> list[tuple[tuple[str, bool], tuple[list[str], list[str]]]]:
    assert _TAG_CONFIG is not None
    query_config, taxonomy = _TAG_CONFIG
    return [
        (key, region_export._work_tags(title, abstract, raw, query_config, taxonomy))
        for key, title, abstract, raw in items
    ]


def _tag_works(
    jobs: list[tuple[tuple[str, bool], str, str | None, Any]], config_dir: Path
) -> dict[tuple[str, bool], tuple[list[str], list[str]]]:
    """Domain and facet tags, computed as country exports do (``region_export._work_tags``)."""
    if not jobs:
        return {}
    workers = min(4, os.cpu_count() or 1)
    if len(jobs) < TAG_PARALLEL_MIN or workers < 2:
        _init_tag_worker(config_dir)
        return dict(_tag_chunk(jobs))
    size = max(500, -(-len(jobs) // (workers * 8)))
    chunks = [jobs[start : start + size] for start in range(0, len(jobs), size)]
    result: dict[tuple[str, bool], tuple[list[str], list[str]]] = {}
    with ProcessPoolExecutor(
        max_workers=workers, initializer=_init_tag_worker, initargs=(config_dir,)
    ) as pool:
        for pairs in pool.map(_tag_chunk, chunks):
            result.update(pairs)
    return result


def build_scope_views(
    global_data: str | Path,
    scope: str,
    *,
    partition_size: int = PARTITION_SIZE,
    region_meta: dict[str, Any] | None = None,
    countries_path: Path | None = None,
    tag_cache: dict[tuple[str, bool], tuple[list[str], list[str]]] | None = None,
) -> dict[Path, bytes]:
    """Return aggregate payloads relative to ``<out>/<scope>`` plus shared details.

    ``tag_cache`` (shared across scopes by the CLI) keeps each work's tags so World and
    the continents tag a work once; tagging is the slow step (~9 ms per work).

    Membership and author/institution counts are based on distinct IDs on affiliation rows.
    """
    if partition_size < 1:
        raise ValueError("partition_size must be positive")
    root = Path(global_data)
    repo_root = Path(__file__).resolve().parents[3]
    works = _read(root / "works.parquet", "works")
    region_rows = _read(root / "work_regions.parquet", "work_regions")
    authorships = _read(root / "authorships.parquet", "authorships")
    institutions = _read(root / "institutions.parquet", "institutions")
    work_ids = _membership(scope, works, region_rows)
    members = set(work_ids)
    works_by_id = {str(row["work_id"]): row for row in works if row.get("work_id") in members}
    author_rows_by_work: dict[str, list[dict]] = defaultdict(list)
    for row in authorships:
        if row.get("work_id") in members:
            author_rows_by_work[str(row["work_id"])].append(row)

    # The partition side table is the only aggregate source for raw metadata. Keep its
    # configured reference labeler and abstract QC in lockstep with country exports.
    raw_values = global_partition.read_work_raw_fields(root / "work_raw_fields.parquet", members)
    raw_by_id = {
        work_id: region_export.raw_fields_from_row(value) for work_id, value in raw_values.items()
    }
    abstract_shared = abstract_qc.misattached_abstract_ids(
        {
            "work_id": work_id,
            "title": work.get("title"),
            "doi": work.get("doi"),
            "abstract": raw_by_id.get(work_id, region_export.RawWorkFields()).abstract,
        }
        for work_id, work in works_by_id.items()
    )
    cache: dict[tuple[str, bool], tuple[list[str], list[str]]] = (
        {} if tag_cache is None else tag_cache
    )
    jobs: list[tuple[tuple[str, bool], str, str | None, region_export.RawWorkFields]] = []
    for work_id, work in works_by_id.items():
        raw = raw_by_id.get(work_id, region_export.RawWorkFields())
        work["journal"] = raw.journal
        # Abstract QC is per scope, so a work is cached once with and once without its abstract.
        masked = work_id in abstract_shared
        key = (work_id, masked)
        if key not in cache:
            jobs.append((key, str(work.get("title") or ""), None if masked else raw.abstract, raw))
    cache.update(_tag_works(jobs, repo_root / "config"))
    for work_id, work in works_by_id.items():
        work["domain_tags"], work["facet_tags"] = cache[(work_id, work_id in abstract_shared)]
    files: dict[Path, bytes] = {Path("membership.json"): _membership_bytes(scope, work_ids)}

    if region_meta is None:
        if countries_path is not None:
            countries = json.loads(Path(countries_path).read_text(encoding="utf-8"))
            last_complete = int(countries["years"]["last_complete"])
            first_year = int(countries["years"].get("first", 1970))
            partial_year = int(countries["years"].get("partial", last_complete + 1))
            counts_by_year = Counter(
                year for work in works_by_id.values() if (year := _year(work)) is not None
            )
            works_by_year = [
                {"year": year, "count": counts_by_year[year]}
                for year in range(first_year, last_complete + 1)
            ]
            works_by_year.append(
                {"year": partial_year, "count": counts_by_year[partial_year], "partial": True}
            )
            region_meta = {
                "name": SCOPE_NAMES[scope],
                "generated_at": countries["generated_at"],
                "works_by_year": works_by_year,
            }
        else:
            counts_by_year = Counter(
                _year(work) for work in works_by_id.values() if _year(work) is not None
            )
            region_meta = {
                "name": SCOPE_NAMES[scope],
                "generated_at": None,
                "works_by_year": [
                    {"year": year, "count": counts_by_year[year], "partial": False}
                    for year in sorted(counts_by_year)
                ],
            }
    topic_works = []
    for work_id in work_ids:
        work = works_by_id[work_id]
        institution_ids = sorted(
            {
                str(row["institution_id"])
                for row in author_rows_by_work.get(work_id, [])
                if row.get("institution_id")
            }
        )
        topic_works.append(
            {
                "work_id": work_id,
                "year": _year(work),
                "domain_tags": sorted({str(tag) for tag in work.get("domain_tags") or [] if tag}),
                "institution_ids": institution_ids,
            }
        )
    topics_script = repo_root / "scripts/build_topics_json.py"
    spec = importlib.util.spec_from_file_location("_scope_build_topics_json", topics_script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load topic builder at {topics_script}")
    topics_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(topics_module)
    generated_at = str(region_meta.get("generated_at") or "1970-01-01T00:00:00+00:00")
    topic_payloads = topics_module.build_region_payloads(
        {"works": topic_works}, scope, generated_at, region_meta=region_meta
    )
    files.update(
        {
            Path(name): topics_module._render(payload).encode("utf-8")
            for name, payload in topic_payloads.items()
        }
    )
    evidence, shared = _build_evidence(
        list(works_by_id.values()), author_rows_by_work, partition_size
    )
    files.update({Path("views") / key: value for key, value in evidence.items()})
    files.update(
        {
            Path("views") / key: value
            for key, value in _build_authors(
                members, works_by_id, authorships, partition_size
            ).items()
        }
    )
    files.update(
        {
            Path("views") / key: value
            for key, value in _build_institutions(
                members, works_by_id, authorships, institutions, partition_size
            ).items()
        }
    )
    shared_by_shard: dict[str, dict[str, dict]] = defaultdict(dict)
    for work_id, detail in shared.items():
        shard = hashlib.sha256(work_id.encode()).hexdigest()[:2]
        shared_by_shard[shard][work_id] = detail
    for shard, records in shared_by_shard.items():
        content = _json(
            {"schema": "shared-work-details-v1", "records": dict(sorted(records.items()))}
        )
        digest = hashlib.sha256(content).hexdigest()[:16]
        files[Path(f"shared/works/{shard}.{digest}.json")] = content
    return files


def merge_shared_details(
    payloads: list[dict[Path, bytes]], existing_root: str | Path | None = None
) -> dict[Path, bytes]:
    """Merge stable-ID detail shards, retaining records already referenced under the output root."""
    grouped: dict[str, dict[str, dict]] = defaultdict(dict)
    if existing_root is not None:
        for path in sorted((Path(existing_root) / "shared/works").glob("*.json")):
            shard = path.name[:2]
            if len(shard) == 2 and all(char in "0123456789abcdef" for char in shard):
                grouped[shard].update(json.loads(path.read_bytes()).get("records", {}))
    for payload in payloads:
        for path, content in payload.items():
            if path.as_posix().startswith("shared/works/"):
                shard = path.name[:2]
                grouped[shard].update(json.loads(content)["records"])
    merged = {}
    for key, records in grouped.items():
        content = _json(
            {"schema": "shared-work-details-v1", "records": dict(sorted(records.items()))}
        )
        digest = hashlib.sha256(content).hexdigest()[:16]
        merged[Path(f"shared/works/{key}.{digest}.json")] = content
    return merged


def write_scope_views(out: str | Path, payload: dict[Path, bytes]) -> None:
    root = Path(out)
    for path, data in sorted(payload.items()):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or target.read_bytes() != data:
            target.write_bytes(data)
