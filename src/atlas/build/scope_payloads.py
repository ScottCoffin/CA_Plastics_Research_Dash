"""Build the Authors and Institutions list snapshots from a region export."""

from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from atlas.regions.registry import SLUG_RE, load_registry
from atlas.regions.scope import DEFAULT_REGION_SLUG

SCHEMA = 1
VIEWS = ("authors", "institutions")
EVIDENCE_CORE = "evidence_core.json"
EVIDENCE_DETAIL_DIR = "evidence_detail"
# Positional files (bit-sets, titles) live under an immutable per-build folder, so a core never
# meets bit-sets or titles from another build even while R2 overwrites other keys in place.
EVIDENCE_BUNDLE_DIR = "evidence_bundle"
EVIDENCE_BUNDLE_FILES = ("facets.json", "facets.bin", "titles.json")
DETAIL_PAGE_SIZE = 100
SUMMARY_LIMIT = 150_000
AUTHOR_PAGE_SIZE = 36
INSTITUTION_PAGE_SIZE = 16
AUTHOR_SORT_FIELDS = (
    "cited_by_count",
    "h_index",
    "plastic_citations",
    "plastic_works_count",
    "m_quotient",
    "rising_score",
)
AUTHOR_FIELDS = (
    "author_id",
    "name",
    "work_count",
    "ca_works_count",
    "first_year",
    "last_year",
    "first_pub_year",
    "last_ca_year",
    "current_in_ca",
    "orcid",
    "plastic_basis",
    "primary_affiliations",
    "rising_pct",
    "institution_ids",
    *AUTHOR_SORT_FIELDS,
)
INSTITUTION_FIELDS = (
    "inst_id",
    "name",
    "atlas_type",
    "ca_flag",
    "author_count",
    "work_count",
    "top_experts",
    "years",
)


def region_directory(root: Path, slug: str) -> Path:
    """Resolve registry paths and allow local exports that have no registry entry yet."""
    if not SLUG_RE.fullmatch(slug):
        raise ValueError(f"Invalid region slug: {slug!r}")
    registry = root / "regions/_registry.yml"
    if registry.is_file():
        try:
            region = load_registry(registry).get(slug)
        except KeyError:
            pass
        else:
            if region.site_data_dir:
                return root / region.site_data_dir
    return root / "site/data" / slug


def _json(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def _pick(row: dict, fields: Iterable[str]) -> dict:
    return {key: row[key] for key in fields if row.get(key) is not None}


def _name_key(name: str | None) -> tuple[str, str, str]:
    text = name or ""
    folded = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in folded if not unicodedata.combining(ch)), folded, text


def _years(works: Iterable[dict]) -> list[int]:
    years = []
    for work in works:
        # The previous model coerces a null or empty year to zero and ignores missing years.
        if "year" in work:
            try:
                years.append(int(work["year"] or 0))
            except (TypeError, ValueError):
                continue
    return years


def _basis(work: dict) -> str:
    if basis := work.get("ca_basis"):
        return basis
    led = work.get("ca_led")
    sampled = work.get("ca_sampled") or work.get("ca_setting") == "sampled"
    if led and sampled:
        return "both"
    if led:
        return "ca-led"
    if sampled:
        return "ca-sampled"
    return "ca-affiliated" if work.get("ca_any_author") else "none"


def _topic_counts(works: Iterable[dict], field: str, *, matrices: bool) -> list:
    counts: Counter[str] = Counter()
    for work in works:
        tags = dict.fromkeys(work.get(field) or ())
        counts.update(tag for tag in tags if tag.startswith("matrix:") == matrices)
    # Keep first-seen order for equal-weight, unknown tags, as in AtlasTopics.weights.
    return list(counts.items())


def _pack_posting(rows: list[int]) -> str:
    """Pack sorted row ordinals as delta-coded unsigned LEB128 for a sparse facet."""
    data = bytearray()
    last = 0
    for row in rows:
        delta = row - last
        last = row
        while delta > 127:
            data.append((delta & 127) | 128)
            delta >>= 7
        data.append(delta)
    return base64.b64encode(data).decode("ascii")


def _author_payload(
    index: dict, institutions: dict[str, dict], oa_by_id: dict[str, bool], citations_first: bool
) -> tuple[dict, dict, list[dict], list]:
    def sort_key(row: dict) -> tuple:
        citations = row.get("plastic_citations")
        base = (
            -(row.get("ca_works_count") or 0),
            -(row.get("work_count") or 0),
            _name_key(row.get("name")),
            row["author_id"],
        )
        if citations_first:
            return (citations is None, -(citations or 0), *base)
        return base

    authors = sorted(index["authors"], key=sort_key)
    work_by_id = {row["work_id"]: row for row in index["works"]}
    postings: dict[str, dict[str, list[int]]] = {
        facet: defaultdict(list)
        for facet in ("tag", "institution", "institutionType", "caBasis", "oa", "now", "early")
    }
    for institution_id, institution in institutions.items():
        postings["institution"][institution_id] = []
        postings["institutionType"][institution.get("atlas_type") or "other"] = []
    for work in index["works"]:
        for tag in (work.get("domain_tags") or []) + (work.get("facet_tags") or []):
            postings["tag"].setdefault(tag, [])

    rows, search, year_bounds = [], [], []
    for ordinal, author in enumerate(authors):
        works = [
            work_by_id[work_id] for work_id in author.get("work_ids") or () if work_id in work_by_id
        ]
        inst_ids = dict.fromkeys(
            inst_id
            for inst_id in (
                inst_id for work in works for inst_id in work.get("institution_ids") or ()
            )
            if inst_id in institutions
        )
        inst_ids.update(
            dict.fromkeys(i for i in author.get("institution_ids") or () if i in institutions)
        )
        tags = sorted(
            {
                tag
                for work in works
                for key in ("domain_tags", "facet_tags")
                for tag in work.get(key) or ()
            }
        )
        bases = {_basis(work) for work in works}
        if "both" in bases or {"ca-led", "ca-sampled"} <= bases:
            basis = "both"
        else:
            basis = next(
                (value for value in ("ca-led", "ca-sampled", "ca-affiliated") if value in bases),
                "none",
            )
        years = _years(works)
        first, latest = (min(years), max(years)) if years else (None, None)
        year_bounds.append([first, latest])
        current = author.get("current_in_ca")
        values = {
            "tag": tags,
            "institution": inst_ids,
            "institutionType": {institutions[i].get("atlas_type") or "other" for i in inst_ids},
            "caBasis": [basis],
            "oa": [
                "oa"
                if any(oa_by_id.get(work["work_id"], work.get("is_oa")) for work in works)
                else "closed"
            ],
            "now": ["ca" if current is True else "outside" if current is False else "unknown"],
            "early": ["1"] if author.get("early_career") else [],
        }
        for facet, keys in values.items():
            for key in keys:
                postings[facet][key].append(ordinal)
        rows.append(
            {
                **_pick(author, AUTHOR_FIELDS),
                "tags": tags,
                "basis": basis,
                "recentCount": sum(year >= latest - 4 for year in years)
                if latest is not None
                else 0,
                "topicWeights": _topic_counts(works, "domain_tags", matrices=False),
                "matrixWeights": _topic_counts(works, "facet_tags", matrices=True),
                "caInstitutions": [
                    {"name": institutions[i]["name"]}
                    for i in inst_ids
                    if institutions[i].get("ca_flag")
                ]
                if not author.get("primary_affiliations")
                else [],
            }
        )
        # Every region's select may offer any metric, so each search row carries all of them.
        search.append(
            [
                author["author_id"],
                author.get("name"),
                author.get("primary_affiliations"),
                author.get("ca_works_count"),
                author.get("work_count"),
                *(author.get(field) for field in AUTHOR_SORT_FIELDS),
            ]
        )

    counts = {
        facet: {key: len(ids) for key, ids in sorted(values.items())}
        for facet, values in postings.items()
    }
    summary = {
        "defaultSort": "plastic_citations" if citations_first else "ca_works",
        "careerDataCount": sum(isinstance(row.get("early_career"), bool) for row in authors),
        "facetCounts": counts,
        "top": [
            _pick(row, ("author_id", "name", "ca_works_count", "plastic_citations"))
            for row in rows[:8]
        ],
    }
    compact = {
        "institutions": [[key, row["name"]] for key, row in sorted(institutions.items())],
        "postings": {
            facet: {key: _pack_posting(ids) for key, ids in sorted(values.items()) if ids}
            for facet, values in postings.items()
        },
        "years": year_bounds,
    }
    return summary, compact, rows, search


def _unscreened(work: dict) -> bool:
    return (
        work.get("plastic_related") is None
        and work.get("screening_status") == "unscreened_query_hit"
    )


def _has_coordinates(institution: dict) -> bool:
    try:
        lat, lon = float(institution["lat"]), float(institution["lon"])
    except (KeyError, TypeError, ValueError):
        return False
    return math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180


def _institution_payload(
    index: dict, institutions: dict[str, dict]
) -> tuple[dict, dict, list[dict]]:
    works_by_inst: dict[str, list] = defaultdict(list)
    for work in index["works"]:
        if work.get("plastic_related") is True or _unscreened(work):
            for inst_id in dict.fromkeys(work.get("institution_ids") or ()):
                works_by_inst[inst_id].append(work)
    rows = []
    for inst_id, institution in institutions.items():
        works = works_by_inst[inst_id]
        if not works:
            continue
        by_year = Counter(_years(works))
        first, last = (min(by_year), max(by_year)) if by_year else (None, None)
        rows.append(
            {
                "institution": _pick(institution, INSTITUTION_FIELDS),
                "taggedCount": len(works),
                "recentCount": sum(count for year, count in by_year.items() if year >= last - 4)
                if last is not None
                else 0,
                "firstYear": first,
                "series": [by_year[year] for year in range(first, last + 1)]
                if first is not None
                else [],
                "topics": _topic_counts(works, "domain_tags", matrices=False)
                + _topic_counts(works, "domain_tags", matrices=True),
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
    tags = sorted({tag for row in rows for tag, _ in row["topics"]})
    tag_keys = {tag: idx for idx, tag in enumerate(tags)}
    compact_rows = []
    types: Counter[str] = Counter()
    topic_counts: Counter[str] = Counter()
    for row in rows:
        inst = row["institution"]
        source = institutions[inst["inst_id"]]
        inst_type = inst.get("atlas_type") or "other"
        types[inst_type] += 1
        topic_counts.update(tag for tag, _ in row["topics"])
        compact_rows.append(
            [
                inst["inst_id"],
                inst["name"],
                inst_type,
                bool(inst.get("ca_flag")),
                row["taggedCount"],
                row["recentCount"],
                [item for tag, count in row["topics"] for item in (tag_keys[tag], count)],
                *([source["lat"], source["lon"]] if _has_coordinates(source) else []),
            ]
        )
    summary = {
        "facetCounts": {
            "type": dict(sorted(types.items())),
            "topic": dict(sorted(topic_counts.items())),
            DEFAULT_REGION_SLUG: sum(row[3] for row in compact_rows),
        },
        "hasLocations": any(_has_coordinates(row) for row in institutions.values()),
        "unscreened": any(_unscreened(work) for work in index["works"]),
        "top": [
            {**_pick(row["institution"], ("inst_id", "name")), "count": row["taggedCount"]}
            for row in rows[:8]
        ],
    }
    return summary, {"tags": tags, "rows": compact_rows}, rows


def _view_files(
    view: str, summary: dict, index: dict, rows: list[dict], size: int
) -> dict[Path, bytes]:
    page_count = max(1, (len(rows) + size - 1) // size)
    files = {
        Path(f"{view}_pages/{page + 1}.json"): _json(rows[page * size : (page + 1) * size])
        for page in range(page_count)
    }
    files[Path(f"{view}_index.json")] = _json(index)
    path = Path(f"{view}_summary.json")
    files[path] = _json({"schema": SCHEMA, "count": len(rows), "pageSize": size, **summary})
    if len(files[path]) > SUMMARY_LIMIT:
        raise ValueError(f"{path} exceeds {SUMMARY_LIMIT:,} bytes")
    return files


def _author_ids_by_name(authors: Iterable[dict] | None) -> dict[str, str]:
    """Name -> author_id for names that belong to exactly one author with a profile (as the table's
    authorIdsByName does), so the Evidence table can link bylines without a lookup file."""
    by_name: dict[str, str | None] = {}
    for author in authors or ():
        author_id, name = author.get("author_id"), author.get("name")
        if not author_id or not name:
            continue
        prior = by_name.get(name, author_id)
        by_name[name] = author_id if prior == author_id else None
    return {name: author_id for name, author_id in by_name.items() if author_id}


def _evidence_payloads(folder: Path, author_ids: dict[str, str]) -> dict[Path, bytes]:
    """Build compact evidence core arrays and rank-ordered detail shards."""
    works = json.loads((folder / "works_detail.json").read_bytes())["works"]
    index = json.loads((folder / "bundle/works_index.json").read_bytes())
    work_ids = index["work_ids"]
    detail_ids = [row["work_id"] for row in works]
    if len(work_ids) != len(set(work_ids)) or len(detail_ids) != len(set(detail_ids)):
        raise ValueError("works_detail.json and works_index.json contain duplicate work_ids")
    if set(work_ids) != set(detail_ids):
        raise ValueError("works_detail.json and works_index.json work_id sets differ")

    by_id = {row["work_id"]: row for row in works}
    ordered = [by_id[work_id] for work_id in work_ids]
    journals = Counter(row.get("journal") for row in ordered if row.get("journal"))
    journal_values = sorted(journals, key=lambda value: (-journals[value], _name_key(value)))
    types = sorted({row["type"] for row in ordered if row.get("type")})
    first_seen = sorted({row["first_seen"] for row in ordered if row.get("first_seen")})
    tags = sorted(
        {
            tag
            for row in ordered
            for field in ("facet_tags", "domain_tags")
            for tag in row.get(field) or ()
        }
    )
    values = {
        "journal": journal_values,
        "type": types,
        "tag": tags,
        "first_seen": first_seen,
    }
    lookups = {
        key: {value: pos for pos, value in enumerate(items)} for key, items in values.items()
    }
    rank_order = sorted(
        range(len(ordered)),
        key=lambda pos: (
            ordered[pos].get("pub_date") in (None, ""),
            -(
                int(ordered[pos]["pub_date"].replace("-", ""))
                if ordered[pos].get("pub_date")
                else 0
            ),
            ordered[pos]["work_id"],
        ),
    )
    ranks = [0] * len(ordered)
    for rank, pos in enumerate(rank_order):
        ranks[pos] = rank

    def optional_index(field: str, row: dict) -> int:
        value = row.get(field)
        return lookups[field].get(value, -1) if value else -1

    flags = []
    for row in ordered:
        flag = 0
        if row.get("is_oa") is True:
            flag |= 1
        elif row.get("is_oa") is False:
            flag |= 2
        if row.get("has_abstract"):
            flag |= 4
        if row.get("ca_led"):
            flag |= 8
        if row.get("plastic_related") is True:
            flag |= 16
        elif row.get("plastic_related") is False:
            flag |= 32
        flags.append(flag)

    count = len(ordered)
    detail_pages = max(1, (count + DETAIL_PAGE_SIZE - 1) // DETAIL_PAGE_SIZE)
    core = {
        "schema": "evidence-core-v1",
        "count": count,
        "detailPageSize": DETAIL_PAGE_SIZE,
        "detailPages": detail_pages,
        "lists": values,
        "work_id": work_ids,
        "year": [
            int(row["year"]) if row.get("year") not in (None, "") else None for row in ordered
        ],
        "pub_date": [
            int(row["pub_date"].replace("-", "")) if row.get("pub_date") else None
            for row in ordered
        ],
        "cited_by_count": [int(row.get("cited_by_count") or 0) for row in ordered],
        "author_count": [int(row.get("author_count") or 0) for row in ordered],
        "journal": [optional_index("journal", row) for row in ordered],
        "type": [optional_index("type", row) for row in ordered],
        "first_seen": [optional_index("first_seen", row) for row in ordered],
        "flags": flags,
        "facet_tags": [
            sorted({lookups["tag"][tag] for tag in row.get("facet_tags") or ()}) for row in ordered
        ],
        "domain_tags": [
            sorted({lookups["tag"][tag] for tag in row.get("domain_tags") or ()}) for row in ordered
        ],
        "rank": ranks,
    }
    files = {}
    for page in range(detail_pages):
        members = rank_order[page * DETAIL_PAGE_SIZE : (page + 1) * DETAIL_PAGE_SIZE]
        rows = []
        for pos in members:
            source = ordered[pos]
            detail = {"work_id": source["work_id"]}
            for key in ("title", "authors", "doi", "oa_url"):
                value = source.get(key)
                if value not in (None, "", []):
                    detail[key] = value
            links = [author_ids.get(name) for name in detail.get("authors", ())]
            if any(links):
                detail["author_ids"] = links
            rows.append(detail)
        files[Path(f"{EVIDENCE_DETAIL_DIR}/{page + 1}.json")] = _json(
            {"schema": "evidence-detail-v1", "page": page + 1, "rows": rows}
        )
    # The front end appends the generation to shard URLs, so a cached shard from an older build is
    # never mixed with a newer core.
    digest = hashlib.sha256()
    for key in sorted(files):
        digest.update(key.as_posix().encode() + b"\0" + files[key])
    core["generation"] = digest.hexdigest()[:16]
    # The bit-sets and titles are positional (bit i is work_id[i]), so this build's copies go to
    # views/evidence_bundle/<bundleVersion>/ and the core names that folder.
    titles = index.get("titles") or []
    if len(titles) != len(work_ids):
        raise ValueError("works_index.json titles do not match its work_ids")
    bundle_files = {
        "facets.json": (folder / "bundle/facets.json").read_bytes(),
        "facets.bin": (folder / "bundle/facets.bin").read_bytes(),
        "titles.json": _json({"schema": "evidence-titles-v1", "titles": titles}),
    }
    bundle = hashlib.sha256()
    for name in EVIDENCE_BUNDLE_FILES:
        bundle.update(name.encode() + b"\0" + bundle_files[name])
    core["bundleVersion"] = bundle.hexdigest()[:16]
    for name in EVIDENCE_BUNDLE_FILES:
        files[Path(f"{EVIDENCE_BUNDLE_DIR}/{core['bundleVersion']}/{name}")] = bundle_files[name]
    files[Path(EVIDENCE_CORE)] = _json(core)
    return files


def build_scope_payloads(folder: Path, slug: str) -> dict[Path, bytes]:
    """Return deterministic paths and bytes relative to the region's views directory."""
    index = json.loads((folder / "index.json").read_bytes())
    inst_rows = json.loads((folder / "institutions.json").read_bytes())["institutions"]
    institutions = {row["inst_id"]: row for row in inst_rows}
    detail = folder / "works_detail.json"
    oa_by_id = (
        {
            row["work_id"]: row["is_oa"]
            for row in json.loads(detail.read_bytes())["works"]
            if row.get("is_oa") is not None
        }
        if detail.is_file()
        else {}
    )
    author_summary, author_index, authors, search = _author_payload(
        index, institutions, oa_by_id, slug == DEFAULT_REGION_SLUG
    )
    inst_summary, inst_index, inst = _institution_payload(index, institutions)
    files = {
        Path("authors_search.json"): _json(search),
        **_view_files("authors", author_summary, author_index, authors, AUTHOR_PAGE_SIZE),
        **_view_files("institutions", inst_summary, inst_index, inst, INSTITUTION_PAGE_SIZE),
    }
    if (
        slug != DEFAULT_REGION_SLUG
        and detail.is_file()
        and (folder / "bundle/works_index.json").is_file()
    ):
        files.update(_evidence_payloads(folder, _author_ids_by_name(index.get("authors"))))
    return files


def expected_scope_files(view: str, summary: dict) -> set[str]:
    """List required snapshot keys relative to views/ for publisher validation."""
    count, size = summary["count"], summary["pageSize"]
    if (
        summary.get("schema") != SCHEMA
        or type(count) is not int
        or count < 0
        or type(size) is not int
        or size < 1
    ):
        raise ValueError(f"Invalid {view} summary")
    pages = max(1, (count + size - 1) // size)
    return {
        f"{view}_summary.json",
        f"{view}_index.json",
        *(f"{view}_pages/{page}.json" for page in range(1, pages + 1)),
        *(["authors_search.json"] if view == "authors" else []),
    }


def expected_evidence_files(core: dict) -> set[str]:
    """Validate evidence core metadata and list its required relative paths."""
    count = core.get("count")
    size = core.get("detailPageSize")
    pages = core.get("detailPages")
    version = core.get("bundleVersion")
    if (
        type(version) is not str
        or not re.fullmatch(r"[0-9a-f]{16}", version)
        or core.get("schema") != "evidence-core-v1"
        or type(count) is not int
        or count < 0
        or type(size) is not int
        or size < 1
        or type(pages) is not int
        or pages != max(1, (count + size - 1) // size)
    ):
        raise ValueError("Invalid evidence core")
    return {
        EVIDENCE_CORE,
        *(f"{EVIDENCE_DETAIL_DIR}/{page}.json" for page in range(1, pages + 1)),
        *(f"{EVIDENCE_BUNDLE_DIR}/{version}/{name}" for name in EVIDENCE_BUNDLE_FILES),
    }


def sync_scope_payloads(folder: Path, files: dict[Path, bytes], *, check: bool) -> list[Path]:
    """Write changed files atomically, or report missing, changed and stale files."""
    stale = {
        path.relative_to(folder)
        for view in VIEWS
        for path in (folder / f"{view}_pages").glob("*.json")
        if re.fullmatch(r"[1-9][0-9]*\.json", path.name)
    } - files.keys()
    stale |= {
        path.relative_to(folder)
        for path in (folder / EVIDENCE_DETAIL_DIR).glob("*.json")
        if re.fullmatch(r"[1-9][0-9]*\.json", path.name)
    } - files.keys()
    stale |= {
        path.relative_to(folder)
        for path in (folder / EVIDENCE_BUNDLE_DIR).glob("*/*")
        if path.is_file()
    } - files.keys()
    if (folder / EVIDENCE_CORE).is_file() and Path(EVIDENCE_CORE) not in files:
        stale.add(Path(EVIDENCE_CORE))
    changes = []
    # Publish pointers after rows and indexes have been written.
    for key in sorted(files, key=lambda path: (path.name.endswith("_summary.json"), path)):
        path = folder / key
        if path.is_file() and path.read_bytes() == files[key]:
            continue
        changes.append(key)
        if not check:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = None
            try:
                with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                    temp = Path(stream.name)
                    stream.write(files[key])
                temp.replace(path)
            finally:
                if temp is not None:
                    temp.unlink(missing_ok=True)
    if not check:
        for key in stale:
            (folder / key).unlink(missing_ok=True)
        # Old evidence bundle folders stay on R2 for readers holding an older core; locally they go.
        for old in (folder / EVIDENCE_BUNDLE_DIR).glob("*"):
            if old.is_dir() and not any(old.iterdir()):
                old.rmdir()
    return changes + sorted(stale)
