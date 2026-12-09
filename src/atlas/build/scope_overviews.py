"""Build compact World and continent ``region-v1`` overview payloads."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from atlas.build.region_pages import (
    AMBASSADORS,
    PAGE_STATUS,
    SCHEMA_VERSION,
    SCREENING_STATUS,
    TOP_INSTITUTIONS,
    TOP_PARTNERS,
    TOP_RESEARCHERS,
    TOP_TOPICS,
    WHAT_THIS_IS,
    WHAT_THIS_IS_NOT,
    build_sections,
    default_config,
    encode,
    read_work_countries,
    validate_payload,
)
from atlas.regions.continents import CONTINENT_BY_ISO, CONTINENT_SLUGS

SCOPE_NAMES = {"world": "World", **{slug: name for name, slug in CONTINENT_SLUGS.items()}}
MAX_BYTES = 150_000


def _short(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    result = value.strip()
    prefix = "https://openalex.org/"
    return result.removeprefix(prefix) or None


def _read_rows(path: Path, columns: list[str]) -> list[dict[str, Any]]:
    return pq.read_table(path, columns=columns).to_pylist()


def build_scope_payloads(
    partition_dir: str | Path,
    countries_path: str | Path,
    *,
    names_path: str | Path | None = None,
) -> dict[str, str]:
    """Return encoded payloads by scope, scanning the membership table exactly once."""
    partition = Path(partition_dir)
    countries = json.loads(Path(countries_path).read_text(encoding="utf-8"))
    explore_names: dict[str, str] = {}
    if names_path is not None and Path(names_path).is_file():
        explore_names = {
            str(row["iso"]): str(row["name"])
            for row in json.loads(Path(names_path).read_text(encoding="utf-8")).get("countries", [])
            if row.get("iso") and row.get("name")
        }

    region_rows = _read_rows(
        partition / "work_regions.parquet", ["work_id", "region_kind", "region_code"]
    )
    work_countries = read_work_countries(region_rows)
    work_path = partition / "works.parquet"
    work_columns = set(pq.read_schema(work_path).names)
    works = _read_rows(
        work_path,
        [
            "work_id",
            "doi",
            "title",
            "publication_date",
            "publication_year",
            "pmid",
            "primary_topic_id",
            "primary_topic_name",
            *[name for name in ("journal", "venue", "source") if name in work_columns],
        ],
    )
    authorships = _read_rows(
        partition / "authorships.parquet",
        [
            "work_id",
            "author_id",
            "author_name",
            "institution_id",
            "institution_name",
            "institution_ror",
            "institution_country",
            "institution_type",
            "author_countries",
        ],
    )

    work_by_id = {str(row["work_id"]): row for row in works if row.get("work_id")}
    author_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in authorships:
        if row.get("work_id"):
            author_rows[str(row["work_id"])].append(row)
    work_ids_by_scope: dict[str, set[str]] = {"world": set(work_by_id)}
    for slug, continent in SCOPE_NAMES.items():
        if slug == "world":
            continue
        work_ids_by_scope[slug] = {
            work_id
            for work_id, codes in work_countries.items()
            if work_id in work_by_id
            and any(CONTINENT_BY_ISO.get(code) == continent for code in codes)
        }

    last_complete = int(countries["years"]["last_complete"])
    first_year = int(countries["years"].get("first", 1970))
    partial_year = int(countries["years"].get("partial", last_complete + 1))
    result: dict[str, str] = {}
    for slug, scope_name in SCOPE_NAMES.items():
        member_ids = work_ids_by_scope[slug]
        selected = [work_by_id[work_id] for work_id in sorted(member_ids) if work_id in work_by_id]
        authors_total = {
            str(row["author_id"])
            for work_id in member_ids
            for row in author_rows.get(work_id, [])
            if row.get("author_id")
        }
        institutions_total = {
            str(row["institution_id"])
            for work_id in member_ids
            for row in author_rows.get(work_id, [])
            if row.get("institution_id")
        }
        by_year: Counter[int] = Counter()
        topics: Counter[str] = Counter()
        topic_names: dict[str, str] = {}
        pmid_count = 0
        years: list[int] = []
        for work in selected:
            year = work.get("publication_year")
            if year is not None:
                years.append(int(year))
                by_year[int(year)] += 1
            pmid_count += bool(work.get("pmid"))
            topic_id = _short(work.get("primary_topic_id"))
            if topic_id:
                topics[topic_id] += 1
                topic_names.setdefault(topic_id, str(work.get("primary_topic_name") or topic_id))

        series = [
            {"year": year, "count": by_year.get(year, 0)}
            for year in range(first_year, last_complete)
        ]
        series.append({"year": last_complete, "count": by_year.get(last_complete, 0)})
        series.append(
            {"year": partial_year, "count": by_year.get(partial_year, 0), "partial": True}
        )

        inst_counts: Counter[str] = Counter()
        inst_info: dict[str, dict[str, Any]] = {}
        researcher_counts: Counter[str] = Counter()
        researcher_names: dict[str, str] = {}
        for work_id in sorted(member_ids):
            seen_inst: set[str] = set()
            seen_author: set[str] = set()
            for row in author_rows.get(work_id, []):
                author_id = _short(row.get("author_id"))
                author_countries = {
                    str(code).upper() for code in (row.get("author_countries") or [])
                }
                inst_country = str(row.get("institution_country") or "").upper()
                in_scope = slug == "world" or any(
                    CONTINENT_BY_ISO.get(code) == scope_name
                    for code in author_countries | ({inst_country} if inst_country else set())
                )
                if author_id and author_id not in seen_author and in_scope:
                    seen_author.add(author_id)
                    researcher_counts[author_id] += 1
                    researcher_names.setdefault(author_id, str(row.get("author_name") or author_id))
                inst_id = _short(row.get("institution_id"))
                inst_in_scope = slug == "world" or CONTINENT_BY_ISO.get(inst_country) == scope_name
                if not inst_id or not inst_in_scope or inst_id in seen_inst:
                    continue
                seen_inst.add(inst_id)
                inst_counts[inst_id] += 1
                inst_info.setdefault(inst_id, row)

        top_institutions = [
            {
                "id": inst_id,
                "name": str(inst_info[inst_id].get("institution_name") or inst_id),
                "ror": _short(inst_info[inst_id].get("institution_ror")),
                "type": inst_info[inst_id].get("institution_type"),
                "works": count,
            }
            for inst_id, count in sorted(inst_counts.items(), key=lambda item: (-item[1], item[0]))[
                :TOP_INSTITUTIONS
            ]
        ]
        top_researchers = [
            {"id": author_id, "name": researcher_names[author_id], "works": count}
            for author_id, count in sorted(
                researcher_counts.items(), key=lambda item: (-item[1], item[0])
            )[:TOP_RESEARCHERS]
        ]

        active_codes = {
            code for work_id in member_ids for code in work_countries.get(work_id, frozenset())
        }
        if slug != "world":
            active_codes = {
                code for code in active_codes if CONTINENT_BY_ISO.get(code) == scope_name
            }
        partner_counts: Counter[str] = Counter()
        for work_id in member_ids:
            for code in work_countries.get(work_id, frozenset()):
                if slug == "world" or CONTINENT_BY_ISO.get(code) != scope_name:
                    partner_counts[code] += 1
        partners = [
            {"iso": code, "name": explore_names.get(code, code), "works": count}
            for code, count in sorted(partner_counts.items(), key=lambda item: (-item[1], item[0]))[
                :TOP_PARTNERS
            ]
        ]

        country_works: Counter[str] = Counter()
        pair_works: Counter[tuple[str, str]] = Counter()
        for work_id in member_ids:
            codes = sorted(
                code
                for code in work_countries.get(work_id, frozenset())
                if slug == "world" or CONTINENT_BY_ISO.get(code) == scope_name
            )
            country_works.update(codes)
            for index, a in enumerate(codes):
                for b in codes[index + 1 :]:
                    pair_works[(a, b)] += 1
        if slug == "world":
            linked_codes = {
                code
                for code, _ in sorted(country_works.items(), key=lambda item: (-item[1], item[0]))[
                    :40
                ]
            }
        else:
            linked_codes = active_codes
        country_links = [
            {"a": a, "b": b, "works": count}
            for (a, b), count in sorted(pair_works.items(), key=lambda item: (-item[1], item[0]))
            if a in linked_codes and b in linked_codes
        ][:60]

        recent_works = []
        ordered_recent = sorted(
            sorted(
                (work_by_id[work_id] for work_id in member_ids),
                key=lambda work: str(work.get("work_id") or ""),
            ),
            key=lambda work: str(work.get("publication_date") or ""),
            reverse=True,
        )
        for work in ordered_recent[:25]:
            work_id = str(work.get("work_id") or "")
            auths = author_rows.get(work_id, [])
            authors_by_position: dict[tuple[int, str], dict[str, Any]] = {}
            for row in auths:
                author_id = _short(row.get("author_id")) or ""
                position = int(row.get("author_position") or 0)
                authors_by_position.setdefault((position, author_id), row)
            first = authors_by_position[min(authors_by_position)] if authors_by_position else {}
            recent_works.append(
                {
                    "id": _short(work_id),
                    "doi": _short(work.get("doi")),
                    "title": str(work.get("title") or ""),
                    "date": work.get("publication_date"),
                    "source": next(
                        (
                            work.get(field)
                            for field in ("journal", "venue", "source")
                            if work.get(field)
                        ),
                        None,
                    ),
                    "first_author": first.get("author_name"),
                    "n_authors": len(authors_by_position),
                    "countries": sorted(work_countries.get(work_id, frozenset())),
                }
            )

        config_iso = "WW" if slug == "world" else "AA"
        payload = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": countries["generated_at"],
            "slug": slug,
            "name": scope_name,
            "iso": config_iso,
            "status": PAGE_STATUS,
            "screening_status": SCREENING_STATUS,
            "what_this_is_and_is_not": {"is": WHAT_THIS_IS, "is_not": WHAT_THIS_IS_NOT},
            "stats": {
                "works_total": len(member_ids),
                "authors_total": len(authors_total),
                "institutions_total": len(institutions_total),
                "first_year": min(years) if years else None,
                "last_complete_year": last_complete,
                "works_with_pmid": pmid_count,
            },
            "works_by_year": series,
            "top_topics": [
                {"id": topic_id, "name": topic_names[topic_id], "count": count}
                for topic_id, count in sorted(topics.items(), key=lambda item: (-item[1], item[0]))[
                    :TOP_TOPICS
                ]
            ],
            "top_institutions": top_institutions,
            "top_researchers": top_researchers,
            "partner_countries": partners,
            "sections": build_sections(default_config(slug, scope_name, config_iso), slug),
            "ambassadors": dict(AMBASSADORS),
            "kind": "world" if slug == "world" else "continent",
            "parent": None if slug == "world" else "world",
            "countries": sorted(active_codes),
            "recent_works": recent_works,
            "country_links": country_links,
            "added_by_day": {},
        }
        problems = _validate_scope_payload(payload)
        if problems:
            raise ValueError(f"{slug}: invalid region payload: {'; '.join(problems)}")
        encoded = encode(payload)
        byte_count = len(encoded.encode("utf-8"))
        if byte_count >= MAX_BYTES:
            raise ValueError(f"{slug}: payload is {byte_count:,} bytes (cap {MAX_BYTES:,})")
        result[slug] = encoded
    return result


def _validate_scope_payload(payload: Mapping[str, Any]) -> list[str]:
    """Validate the region-v1 contract plus scope-only Explore data."""
    extras = {"recent_works", "country_links"}
    base = {key: value for key, value in payload.items() if key not in extras}
    problems = validate_payload(base, aggregate=True)
    recent = payload.get("recent_works")
    if not isinstance(recent, list) or len(recent) > 25:
        problems.append("recent_works must be a list of at most 25 works")
    else:
        required = {
            "id",
            "doi",
            "title",
            "date",
            "source",
            "first_author",
            "n_authors",
            "countries",
        }
        for row in recent:
            if not isinstance(row, Mapping) or set(row) != required:
                problems.append("recent_works rows must match the Explore recent shape")
                break
    links = payload.get("country_links")
    if not isinstance(links, list) or len(links) > 60:
        problems.append("country_links must be a list of at most 60 pairs")
    elif any(
        not isinstance(row, Mapping)
        or set(row) != {"a", "b", "works"}
        or not isinstance(row.get("a"), str)
        or not isinstance(row.get("b"), str)
        or not isinstance(row.get("works"), int)
        or row["works"] < 1
        for row in links
    ):
        problems.append("country_links rows must contain country pair counts")
    return problems


def write_scope_payloads(
    payloads: Mapping[str, str], out_dir: str | Path, *, check: bool = False, flat: bool = False
) -> int:
    """Write payloads atomically, or verify existing files byte-for-byte with ``check``."""
    root = Path(out_dir)
    failed = False
    for slug, encoded in payloads.items():
        path = root / (f"{slug}.json" if flat else f"{slug}/region.json")
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != encoded:
                print(f"FAIL: {slug}: missing or stale {path}")
                failed = True
                continue
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".json.tmp")
            temp.write_text(encoded, encoding="utf-8", newline="\n")
            temp.replace(path)
        payload = json.loads(encoded)
        print(
            f"{'PASS' if check else 'wrote'}: {slug}: works {payload['stats']['works_total']:,}, "
            f"institutions {len(payload['top_institutions'])}, "
            f"researchers {len(payload['top_researchers'])}, {len(encoded.encode('utf-8')):,} bytes"
        )
    return int(failed)
