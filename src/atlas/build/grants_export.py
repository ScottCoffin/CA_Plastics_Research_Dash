"""Slim grants export for the Funding tab (S8.10).

Reads the S8.6 de-duplicated grants table and the S2.2 institutions table and
writes the region's ``grants.json``: one row per grant (no abstracts, no contact
details), per-source amount basis captions, and precomputed aggregates. Output is
deterministic for a fixed ``generated_at`` and input.

Amounts are never normalised across sources. Each row carries the basis that
its source reports, and the payload carries the caveat text for every source.

When a query configuration is supplied, ``plastic_related`` is recomputed for
every row with ``grant_plastic_decision``, using reviewed decisions from
``curation/grant_relevance.csv`` where they exist. This lets the public flag
change without re-ingesting the sources.
"""

from __future__ import annotations

import csv
import gzip
import json
import re
import unicodedata
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from atlas.build.grant_sectors import SectorRules, load_sector_rules
from atlas.ingest.grants.dedupe import cluster_rows
from atlas.ingest.grants.normalize import grant_plastic_decision
from atlas.nlp.labels import _taxonomy_tags
from atlas.util.safe_url import safe_http_url

SCHEMA_VERSION = "s8.10"
PI_LIMIT = 3
UNKNOWN = "unknown"
FEDERAL_SOURCES = frozenset({"nih_reporter", "nsf_awards", "usaspending"})
# California Sea Grant is a NOAA-funded, state-hosted program; it is classed as state.
STATE_SOURCES = frozenset(
    {"ca_sea_grant", "opc_council", "delta_science_tracker", "scc_board", "state_funders"}
)
AMOUNT_BASIS: dict[str, str] = {
    "nih_reporter": (
        "NIH RePORTER award_amount, reported as the fiscal-year total cost. "
        "Not verified as life-of-award."
    ),
    "nsf_awards": (
        "NSF estimatedTotalAmt, the anticipated total award value. Not fundsObligatedAmt. "
        "Life-of-award or current-year basis not verified."
    ),
    "usaspending": (
        "USAspending Award Amount, the obligated total as the award record reports it. "
        "It may cover obligations to date."
    ),
    "ca_sea_grant": ("Sea Grant amount as announced. Most award records report no amount."),
    "opc_council": "Amount as approved by the Ocean Protection Council (staff summary).",
    "swrcb_faast": (
        "FAAST requested funds for an awarded proposal. The executed agreement amount may differ."
    ),
    "delta_science_tracker": "Amount as reported by the Delta Science Tracker.",
    "scc_board": "Amount as reported by the State Coastal Conservancy.",
    "state_funders": "Amount as reported in the state funder export. Some are 'up to' caps.",
}
DEFAULT_AMOUNT_BASIS = "As reported by the source. Amount basis not documented."
CAVEAT = (
    "Awards as reported by each source. This is not a complete record of public funding. "
    "Amounts follow each source's own basis (see amount_basis) and are not comparable "
    "or additive across sources or fiscal years. Each pass-through award appears once, "
    "on its lowest-level record; funder_chain shows the path. Plastic relevance and "
    "topic tags are provisional rule-based labels. An award listed here does not show "
    "that the funded work has been completed or is current."
)
ROW_KEYS: tuple[str, ...] = (
    "grant_key",
    "source",
    "title",
    "pi_names",
    "org",
    "org_state",
    "institution_type",
    "start",
    "end",
    "fiscal_year",
    "amount",
    "currency",
    "amount_basis",
    "funder",
    "funder_type",
    "program",
    "funder_chain",
    "url",
    "plastic_related",
    "domain_tags",
    "ca_led",
    "sector",
    "sector_detail",
    "funder_agency",
)
INSTITUTION_COLUMNS: tuple[str, ...] = ("display_name", "ror_id", "atlas_type")
ROR_PREFIX = "https://ror.org/"
NATIONAL_SCHEMA_VERSION = "funding-awards-v1"
NATIONAL_CAVEAT = (
    "National federal awards are a partial source-reported index, not a complete funding record. "
    "Coverage and geography vary by source. Amount bases are source-specific and must not be "
    "compared or added across sources or fiscal years. Relevance labels are provisional rules."
)
NATIONAL_SOURCES: dict[str, dict[str, str]] = {
    "usaspending": {
        "name": "USAspending.gov",
        "url": "https://www.usaspending.gov/",
        "citation": "USAspending award records",
        "query_basis": (
            "National recipient and place-of-performance searches; "
            "DoD contracts labelled separately."
        ),
    },
    "nih_reporter": {
        "name": "NIH RePORTER",
        "url": "https://reporter.nih.gov/",
        "citation": "NIH RePORTER project records",
        "query_basis": "National terms search; source recipient state retained when reported.",
    },
    "nsf_awards": {
        "name": "NSF Award Search",
        "url": "https://www.nsf.gov/awardsearch/",
        "citation": "NSF Award Search records",
        "query_basis": "National keyword searches; source recipient state retained when reported.",
    },
}
EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
US_STATES_AND_TERRITORIES = frozenset(
    (
        "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV"
        " NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC AS GU MP PR VI UM"
    ).split()
)


def funder_type(source: str) -> str:
    """Return ``federal``, ``state`` or ``other`` for a grant source name."""

    if source in FEDERAL_SOURCES:
        return "federal"
    if source in STATE_SOURCES:
        return "state"
    return "other"


def _fiscal_year_start_month(source: str) -> int:
    """Return the first month of the fiscal year used for ``fiscal_year``.

    Federal sources and Sea Grant use the October fiscal year; state sources use
    the July fiscal year. Other sources use the calendar year.
    """

    if source in FEDERAL_SOURCES or source == "ca_sea_grant":
        return 10
    if source in STATE_SOURCES:
        return 7
    return 1


def fiscal_year(start: date | None, source: str) -> int | None:
    """Return the fiscal year that contains ``start``, or ``None`` when undated."""

    if start is None:
        return None
    month = _fiscal_year_start_month(source)
    return start.year + 1 if month > 1 and start.month >= month else start.year


def amount_basis(source: str) -> str:
    """Return the caption for what a source's ``amount`` means."""

    return AMOUNT_BASIS.get(source, DEFAULT_AMOUNT_BASIS)


def normalize_name(text: str | None) -> str:
    """Casefold and strip accents and punctuation so names compare exactly."""

    if not text:
        return ""
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", folded.casefold()).strip()


def _ror_id(value: str | None) -> str:
    text = (value or "").strip()
    return text[len(ROR_PREFIX) :] if text.startswith(ROR_PREFIX) else text


def _unique_or_unknown(values: dict[str, set[str]]) -> dict[str, str]:
    return {key: next(iter(types)) if len(types) == 1 else UNKNOWN for key, types in values.items()}


def build_institution_index(
    institutions: Iterable[Mapping[str, Any]],
) -> tuple[dict[str, str], dict[str, str]]:
    """Return ``(by_ror, by_name)`` lookups to ``atlas_type``.

    A key with more than one institution type maps to ``unknown``, so the
    lookup never guesses between conflicting records.
    """

    by_ror: dict[str, set[str]] = {}
    by_name: dict[str, set[str]] = {}
    for row in institutions:
        atlas_type = (row.get("atlas_type") or "").strip() or UNKNOWN
        ror = _ror_id(row.get("ror_id"))
        if ror:
            by_ror.setdefault(ror, set()).add(atlas_type)
        name = normalize_name(row.get("display_name"))
        if name:
            by_name.setdefault(name, set()).add(atlas_type)
    return _unique_or_unknown(by_ror), _unique_or_unknown(by_name)


def institution_type(
    org: str | None, org_ror: str | None, by_ror: Mapping[str, str], by_name: Mapping[str, str]
) -> str:
    """Return the institution type for a recipient, joining on ROR then exact name."""

    ror = _ror_id(org_ror)
    if ror and ror in by_ror:
        return by_ror[ror]
    name = normalize_name(org)
    return by_name.get(name, UNKNOWN) if name else UNKNOWN


def _strings(values: Sequence[Any] | None) -> list[str]:
    return [str(value).strip() for value in (values or []) if str(value or "").strip()]


def _iso(value: date | None) -> str | None:
    return value.isoformat() if value else None


def export_row(
    row: Mapping[str, Any], by_ror: Mapping[str, str], by_name: Mapping[str, str]
) -> dict[str, Any]:
    """Map one merged grants record onto the slim public row.

    Only the fields in ``ROW_KEYS`` are copied, so abstracts never reach the output.
    """

    source = str(row["source"])
    start = row.get("start")
    end = row.get("end")
    amount = row.get("amount")
    return {
        "grant_key": str(row["grant_key"]),
        "source": source,
        "title": str(row["title"]).strip(),
        "pi_names": _strings(row.get("pi_names"))[:PI_LIMIT],
        "org": row.get("org") or None,
        "org_state": row.get("org_state") or None,
        "institution_type": institution_type(row.get("org"), row.get("org_ror"), by_ror, by_name),
        "start": _iso(start),
        "end": _iso(end),
        "fiscal_year": fiscal_year(start, source),
        "amount": round(float(amount), 2) if amount is not None else None,
        "currency": row.get("currency") or None,
        "amount_basis": amount_basis(source),
        "funder": row.get("funder") or None,
        "funder_type": funder_type(source),
        "program": row.get("program") or None,
        "funder_chain": _strings(row.get("funder_chain")),
        "url": safe_http_url(row.get("url")),
        "plastic_related": row.get("plastic_related"),
        "domain_tags": _strings(row.get("domain_tags")),
        "ca_led": row.get("ca_led"),
    }


def _sort_key(row: Mapping[str, Any]) -> tuple[str, str]:
    return (row["start"] or "9999-12-31", row["grant_key"])


def _aggregate(rows: Sequence[Mapping[str, Any]], keys: Sequence[str]) -> list[dict[str, Any]]:
    buckets: dict[tuple, dict[str, Any]] = {}
    for row in rows:
        key = tuple(row[name] for name in keys)
        bucket = buckets.setdefault(
            key,
            {
                **{name: row[name] for name in keys},
                "count": 0,
                "amount_count": 0,
                "amount_sum": 0.0,
            },
        )
        bucket["count"] += 1
        if row["amount"] is not None:
            bucket["amount_count"] += 1
            bucket["amount_sum"] += row["amount"]
    result = []
    for key in sorted(buckets):
        bucket = buckets[key]
        bucket["amount_sum"] = round(bucket["amount_sum"], 2)
        result.append(bucket)
    return result


def build_payload(
    rows: Sequence[Mapping[str, Any]],
    institutions: Iterable[Mapping[str, Any]] = (),
    *,
    generated_at: str,
    input_rows: int | None = None,
    sector_rules: SectorRules | None = None,
) -> dict[str, Any]:
    """Build the public grants payload from merged grant and institution records.

    ``sector``/``sector_detail`` (recipient organisation group) and ``funder_agency``
    come from ``config/grant_sectors.yml`` (see ``atlas.build.grant_sectors``).
    """

    by_ror, by_name = build_institution_index(institutions)
    exported = [export_row(row, by_ror, by_name) for row in rows]
    rules = sector_rules or load_sector_rules()
    for row in exported:
        row["sector"], row["sector_detail"] = rules.sector(row["org"], row["institution_type"])
        row["funder_agency"] = rules.agency(row["funder_chain"], row["funder"])
    keys = [row["grant_key"] for row in exported]
    if len(set(keys)) != len(keys):
        raise ValueError("grant_key values must be unique")
    exported.sort(key=_sort_key)

    per_source: dict[str, dict[str, Any]] = {}
    for row in exported:
        entry = per_source.setdefault(
            row["source"],
            {
                "rows": 0,
                "funder_type": row["funder_type"],
                "amount_basis": row["amount_basis"],
                "amount_rows": 0,
            },
        )
        entry["rows"] += 1
        entry["amount_rows"] += row["amount"] is not None

    dated = [row for row in exported if row["fiscal_year"] is not None]
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "caveat": CAVEAT,
        "counts": {
            "input_rows": len(rows) if input_rows is None else input_rows,
            "exported_rows": len(exported),
            "undated_rows": len(exported) - len(dated),
        },
        "sources": {name: per_source[name] for name in sorted(per_source)},
        "columns": list(ROW_KEYS),
        "rows": exported,
        "aggregates": {
            "by_year_funder_type": _aggregate(dated, ("fiscal_year", "funder_type")),
            "by_institution_type": _aggregate(exported, ("institution_type",)),
            "by_sector": _aggregate(exported, ("sector",)),
            "by_funder_agency": _aggregate(exported, ("funder_agency",)),
        },
        "sector_labels": dict((sector_rules or rules).labels),
    }


def _national_geography(
    row: Mapping[str, Any], usaspending_units: Collection[str]
) -> tuple[str, str, str | None]:
    """Return scope basis, geography basis, and recipient country from explicit evidence."""
    state = str(row.get("org_state") or "").strip().upper()
    has_us_recipient = "us_recipient" in usaspending_units or state in US_STATES_AND_TERRITORIES
    has_us_performance = "us_pop" in usaspending_units
    if has_us_recipient:
        basis = "both" if has_us_performance else "recipient"
        return "united-states:recipient", basis, "US"
    if has_us_performance:
        return "united-states:place_of_performance", "place_of_performance", None
    return "unassigned", "unknown", None


def _national_row(
    row: Mapping[str, Any],
    *,
    by_ror: Mapping[str, str],
    by_name: Mapping[str, str],
    usaspending_units: Collection[str],
    record_type: str,
    local_org_ror: str | None,
    sector_rules: SectorRules,
) -> dict[str, Any]:
    source = str(row["source"])
    scope_basis, geography_basis, country = _national_geography(row, usaspending_units)
    url = row.get("url")
    # National awards come from federal sites, which all use https.
    url = safe_http_url(url) if str(url).startswith("https://") else None
    org = row.get("org")
    type_ror = local_org_ror or row.get("org_ror")
    recipient_type = institution_type(org, type_ror, by_ror, by_name)
    sector, sector_detail = sector_rules.sector(org, recipient_type)
    return {
        "id": str(row["grant_key"]),
        "record_type": record_type,
        "source": source,
        "title": str(row.get("title") or "").strip(),
        "funder": row.get("funder") or None,
        "program": row.get("program") or None,
        "recipient": row.get("org") or None,
        "recipient_country": country,
        "recipient_state": row.get("org_state") or None,
        "recipient_county": None,
        "org_ror": local_org_ror,
        "institution_type": recipient_type,
        "sector": sector,
        "sector_detail": sector_detail,
        "start": _iso(row.get("start")),
        "end": _iso(row.get("end")),
        "fiscal_year": fiscal_year(row.get("start"), source),
        "amount": round(float(row["amount"]), 2) if row.get("amount") is not None else None,
        "currency": row.get("currency") or None,
        "amount_basis": (
            "USAspending reported contract award value; source-specific obligation basis."
            if record_type == "contract"
            else amount_basis(source)
        ),
        "funder_chain": _strings(row.get("funder_chain")),
        "url": url,
        "plastic_related": row.get("plastic_related"),
        "domain_tags": _strings(row.get("domain_tags")),
        "scope_basis": scope_basis,
        "geography_basis": geography_basis,
        "source_ids": [str(row.get("source_award_id") or row["grant_key"])],
    }


def build_national_payload(
    source_rows: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    generated_at: str,
    checked_dates: Mapping[str, str | None] | None = None,
    state_metadata: Mapping[str, Mapping[str, Any]] | None = None,
    institutions: Iterable[Mapping[str, Any]] = (),
    sector_rules: SectorRules | None = None,
    query_config: Mapping[str, Any] | None = None,
    relevance: Mapping[str, bool] | None = None,
    owner_reviewed: Collection[str] | None = None,
    pending_review: Collection[str] | None = None,
    previous_rows: Sequence[Mapping[str, Any]] | None = None,
    window_start_fy: int | None = None,
) -> dict[str, Any]:
    """Build the national federal awards index from any available source tables.

    Rows that pass only on a strong abstract term, and rows still queued for owner
    review (``pending_review``), are held back and counted in ``held_for_review``.
    """
    pending = frozenset(pending_review or ())
    reviewed = frozenset(owner_reviewed or ())
    checked_dates = checked_dates or {}
    state_metadata = state_metadata or {}
    rows: list[dict[str, Any]] = []
    for source in NATIONAL_SOURCES:
        for raw in source_rows.get(source, ()):
            rows.append({**raw, "_table": source})
    # Source rows are keyed uniquely per table. The established cross-table matcher
    # selects one representative and preserves the input table's ranking policy.
    dedupe = cluster_rows(rows)
    representatives = {
        item["grant_key"] for item in dedupe.assignments if item["is_representative"]
    }
    by_key = {str(row["grant_key"]): row for row in rows}
    reps = [by_key[key] for key in representatives]
    if query_config is not None:
        apply_plastic_decisions(reps, query_config, relevance, owner_reviewed)
    else:
        # Existing normalized plastic_related is the classifier result when no
        # query configuration is provided (fixture/library use).
        pass

    def held(row: Mapping[str, Any]) -> bool:
        return (
            row.get("_plastic_basis") == "abstract_strong_term"
            or str(row.get("grant_key")) in pending
        )

    held_for_review = sum(row.get("plastic_related") is True and held(row) for row in reps)
    reps = [row for row in reps if row.get("plastic_related") is True and not held(row)]
    by_ror, by_name = build_institution_index(institutions)
    rules = sector_rules or load_sector_rules()
    local_matches: dict[str, set[str]] = {}
    local_ror_by_id: dict[str, tuple[str, str]] = {}
    for institution in institutions:
        if str(institution.get("country_code") or "").upper() != "US":
            continue
        ror = _ror_id(institution.get("ror_id"))
        region = str(institution.get("region") or "").strip().upper()
        name = normalize_name(institution.get("display_name"))
        if ror and region:
            local_ror_by_id[ror] = (region, ror)
            if name:
                local_matches.setdefault(name + "|" + region, set()).add(ror)
    exported: list[dict[str, Any]] = []
    contract_keys: set[str] = set()
    us_units_by_key: dict[str, set[str]] = {}
    contract_state = state_metadata.get("usaspending", {})
    for key, units in (contract_state.get("provenance") or {}).items():
        units = units if isinstance(units, list) else []
        us_units_by_key[str(key)] = {str(unit).split(":", 1)[-1] for unit in units}
        if any(str(unit).endswith(":us_contracts") for unit in units):
            contract_keys.add(str(key))
    for row in reps:
        source = str(row["source"])
        recipient_state = str(row.get("org_state") or "").strip().upper()
        local_ror: str | None = None
        supplied_ror = _ror_id(row.get("org_ror"))
        if supplied_ror in local_ror_by_id:
            region, matched_ror = local_ror_by_id[supplied_ror]
            if recipient_state == region:
                local_ror = matched_ror
        if local_ror is None and recipient_state:
            matches = local_matches.get(
                normalize_name(row.get("org")) + "|" + recipient_state, set()
            )
            if len(matches) == 1:
                local_ror = next(iter(matches))
        exported.append(
            _national_row(
                row,
                by_ror=by_ror,
                by_name=by_name,
                usaspending_units=us_units_by_key.get(str(row["grant_key"]), set())
                if source == "usaspending"
                else set(),
                record_type="contract"
                if source == "usaspending" and str(row["grant_key"]) in contract_keys
                else "award",
                local_org_ror=(f"{ROR_PREFIX}{local_ror}" if local_ror else None),
                sector_rules=rules,
            )
        )
    ids = [row["id"] for row in exported]
    if len(set(ids)) != len(ids):
        raise ValueError("national award identifiers must be unique after deduplication")
    carried = 0
    if previous_rows is not None:
        current_ids = set(ids)
        for previous in previous_rows:
            key = previous.get("id")
            year = previous.get("fiscal_year")
            if (
                key is None
                or key in current_ids
                or not isinstance(year, int)
                or isinstance(year, bool)
                or window_start_fy is None
                or year >= window_start_fy
                or key in pending
                or (key in reviewed and relevance is not None and relevance.get(key) is False)
            ):
                continue
            carried_row = dict(previous)
            carried_type = institution_type(
                carried_row.get("recipient"), carried_row.get("org_ror"), by_ror, by_name
            )
            carried_row["institution_type"] = carried_type
            carried_row["sector"], carried_row["sector_detail"] = rules.sector(
                carried_row.get("recipient"), carried_type
            )
            exported.append(carried_row)
            current_ids.add(key)
            carried += 1
    exported.sort(key=lambda row: (row["start"] or "9999-12-31", row["id"]))
    if EMAIL_RE.search(json.dumps(exported, ensure_ascii=True)):
        raise ValueError("email-like string found in national public awards payload")
    sources: dict[str, dict[str, Any]] = {}
    for source, metadata in NATIONAL_SOURCES.items():
        row_count = sum(1 for row in exported if row["source"] == source)
        checked = checked_dates.get(source)
        sources[source] = {
            "source_id": source,
            **metadata,
            "checked_date": checked,
            "available": source in source_rows,
            "input_rows": len(source_rows.get(source, ())),
            "exported_rows": row_count,
        }
    counts = {
        "input_rows": len(rows),
        "deduplicated_rows": len(representatives),
        "exported_rows": len(exported),
        "held_for_review": held_for_review,
        "unassigned_rows": sum(row["scope_basis"] == "unassigned" for row in exported),
        "contract_rows": sum(row["record_type"] == "contract" for row in exported),
    }
    # Keep the legacy no-carry payload byte-for-byte stable.
    if previous_rows is not None:
        counts["carried_forward_rows"] = carried
    return {
        "schema_version": NATIONAL_SCHEMA_VERSION,
        "generated_at": generated_at,
        "caveat": NATIONAL_CAVEAT,
        "rows": exported,
        "sources": sources,
        "counts": counts,
        "sector_labels": dict(rules.labels),
        "privacy": {"public_only": True, "contains_personal_data": False},
    }


def write_national_payload(
    payload: Mapping[str, Any], output: Path, *, check: bool = False
) -> dict[str, int]:
    data = serialize(payload)
    raw_bytes, compressed_bytes = len(data), gzip_size(data)
    if raw_bytes > 2_000_000 or compressed_bytes > 500_000:
        raise ValueError(
            "national awards payload exceeds size budget "
            f"({raw_bytes} raw, {compressed_bytes} gzip)"
        )
    if EMAIL_RE.search(data.decode("ascii")):
        raise ValueError("email-like string found in national public awards payload")
    if check:
        if not output.exists() or output.read_bytes() != data:
            raise ValueError(f"output differs: {output}")
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(data)
    return {"raw_bytes": raw_bytes, "gzip_bytes": compressed_bytes}


def serialize(payload: Mapping[str, Any]) -> bytes:
    """Return compact, sorted, ASCII JSON bytes with a trailing newline."""

    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return (text + "\n").encode("ascii")


def gzip_size(data: bytes) -> int:
    """Return the gzip size of ``data`` at level 9 with no timestamp (deterministic)."""

    return len(gzip.compress(data, compresslevel=9, mtime=0))


def read_merged(path: Path) -> list[dict[str, Any]]:
    """Read the merged grants Parquet as a list of records."""

    return pq.read_table(path).to_pylist()


def apply_plastic_decisions(
    rows: Sequence[dict[str, Any]],
    query_config: Mapping[str, Any],
    overrides: Mapping[str, bool] | None = None,
    owner_reviewed: Collection[str] | None = None,
    taxonomy: Mapping[str, Any] | None = None,
) -> None:
    """Set ``plastic_related`` on each merged row in place (see ``grant_plastic_decision``).

    With ``taxonomy``, ``domain_tags`` are recomputed from title + abstract so taxonomy
    changes (e.g. the 2026-11-11 Risk assessment topic) reach grants without re-ingest.
    """

    for row in rows:
        row["plastic_related"], row["_plastic_basis"] = grant_plastic_decision(
            row.get("title"),
            row.get("abstract"),
            query_config,
            overrides=overrides,
            grant_key=row.get("grant_key"),
            owner_reviewed=owner_reviewed,
        )
        if taxonomy is not None:
            text = " ".join(str(row.get(k) or "") for k in ("title", "abstract"))
            row["domain_tags"] = list(
                _taxonomy_tags(text, [], taxonomy, title=str(row.get("title") or ""))[0]
            )


def read_institutions(path: Path) -> list[dict[str, Any]]:
    """Read the institution columns needed for the type join."""

    if not path.exists():
        return []
    return pq.read_table(path, columns=list(INSTITUTION_COLUMNS)).to_pylist()


def check_dedupe_map(path: Path, grant_keys: Iterable[str]) -> int:
    """Confirm every exported key is a cluster representative; return map row count."""

    with path.open(newline="", encoding="utf-8") as handle:
        records = list(csv.DictReader(handle))
    representatives = {
        record["grant_key"] for record in records if record["is_representative"] == "True"
    }
    missing = sorted(set(grant_keys) - representatives)
    if missing:
        raise ValueError(f"{len(missing)} exported grant_key values are not dedupe representatives")
    return len(records)


def build_from_paths(
    *,
    merged: Path,
    institutions: Path,
    dedupe_map: Path | None,
    output: Path,
    generated_at: str,
    query_config: Mapping[str, Any] | None = None,
    relevance: Mapping[str, bool] | None = None,
    owner_reviewed: Collection[str] | None = None,
    taxonomy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Write ``output`` from the Parquet inputs and return a count-only summary.

    Pass ``query_config`` to recompute ``plastic_related`` at export; ``relevance``
    holds the reviewed decisions. Without ``query_config`` the merged flag is kept.
    """

    rows = read_merged(merged)
    if query_config is not None:
        apply_plastic_decisions(rows, query_config, relevance, owner_reviewed, taxonomy)
    payload = build_payload(rows, read_institutions(institutions), generated_at=generated_at)
    map_rows = None
    if dedupe_map is not None and dedupe_map.exists():
        map_rows = check_dedupe_map(dedupe_map, [row["grant_key"] for row in payload["rows"]])
    data = serialize(payload)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    return {
        "output": str(output),
        "exported_rows": payload["counts"]["exported_rows"],
        "undated_rows": payload["counts"]["undated_rows"],
        "sources": {name: info["rows"] for name, info in payload["sources"].items()},
        "dedupe_map_rows": map_rows,
        "raw_bytes": len(data),
        "gzip_bytes": gzip_size(data),
    }
