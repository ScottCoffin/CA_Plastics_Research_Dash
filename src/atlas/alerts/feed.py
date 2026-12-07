"""Weekly "new works" feed for global email alerts (ALERTS-GLOBAL slice 1).

Pure logic only: week bounds, abstract excerpts, work and source normalisation, the
checksummed payload and the page-collection loop. Network access and the OpenAlex budget
guard live in ``scripts/fetch_alert_week.py`` and are passed in as callables, so the
rules here are testable offline.

Design: docs/ALERTS_GLOBAL_DESIGN.md sections 4.1-4.3 and 9.1.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlencode

from atlas.ingest.normalize import compact_id, redact_emails
from atlas.ingest.openalex import OPENALEX_BASE
from atlas.nlp.labels import _taxonomy_tags
from atlas.regions.scope import registry_row_matcher

SCHEMA_VERSION = "alerts-week-v1"
PAGE_SIZE = 100
SOURCE_BATCH = 100
# Reserved credits per attempted search page (design 4.2).
CREDITS_PER_PAGE = 10
EXCERPT_MAX_WORDS = 80
EXCERPT_MAX_BYTES = 1200
AUTHOR_NAME_MAX = 100
AUTHOR_NAMES_MAX = 20
SOURCE_FIELDS = "id,display_name,issn_l,summary_stats,type"
RUN_STATUSES = frozenset({"complete", "empty", "exhausted", "partial"})
ABSTRACT_STATES = frozenset({"unavailable", "complete", "truncated"})
# Grapheme-cluster joiners: zero-width joiner and variation selectors.
_ZERO_WIDTH_JOINER = chr(0x200D)


class FetchStop(Exception):
    """A page source stopped the run. ``status`` is ``exhausted`` or ``partial``."""

    def __init__(self, status: str, reason: str = "") -> None:
        super().__init__(reason or status)
        if status not in {"exhausted", "partial"}:
            raise ValueError(f"unknown stop status: {status}")
        self.status = status


class PageBudget:
    """Counts page attempts (retries included) against ``max_pages``."""

    def __init__(self, max_pages: int) -> None:
        if max_pages < 1:
            raise ValueError("max_pages must be at least 1")
        self.max_pages = max_pages
        self.attempts = 0

    def take(self) -> None:
        if self.attempts >= self.max_pages:
            raise FetchStop("exhausted", "max pages reached")
        self.attempts += 1


# ---------------------------------------------------------------------------
# Week bounds
# ---------------------------------------------------------------------------


def week_bounds(day: date) -> tuple[date, date]:
    """Monday and Sunday of the ISO week that contains ``day``."""

    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)


def previous_week_bounds(today: date) -> tuple[date, date]:
    """Monday and Sunday of the full week before the week containing ``today``."""

    monday, _ = week_bounds(today)
    return week_bounds(monday - timedelta(days=1))


# ---------------------------------------------------------------------------
# Abstracts
# ---------------------------------------------------------------------------


def rebuild_abstract(index: object) -> str:
    """Plain text from an OpenAlex ``abstract_inverted_index`` (word -> positions)."""

    if not isinstance(index, Mapping) or not index:
        return ""
    slots: dict[int, str] = {}
    for word, positions in index.items():
        if not isinstance(word, str) or not isinstance(positions, list):
            continue
        for position in positions:
            if isinstance(position, int) and not isinstance(position, bool) and position >= 0:
                slots[position] = word
    return " ".join(slots[position] for position in sorted(slots))


def _normalise_space(text: str) -> str:
    return " ".join(text.split())


def _graphemes(text: str) -> list[str]:
    """Approximate grapheme clusters: a base character plus any marks or joined characters."""

    clusters: list[str] = []
    for char in text:
        joins_previous = bool(clusters) and (
            unicodedata.category(char) in {"Mn", "Me", "Mc"}
            or char in {_ZERO_WIDTH_JOINER, chr(0xFE0E), chr(0xFE0F)}
            or clusters[-1].endswith(_ZERO_WIDTH_JOINER)
        )
        if joins_previous:
            clusters[-1] += char
        else:
            clusters.append(char)
    return clusters


def _grapheme_prefix(token: str, max_bytes: int) -> str:
    kept = ""
    for cluster in _graphemes(token):
        candidate = kept + cluster
        if len(candidate.encode("utf-8")) > max_bytes:
            break
        kept = candidate
    return kept


def abstract_excerpt(index: object) -> tuple[str | None, str]:
    """Return ``(excerpt, state)`` for a work's inverted index.

    The excerpt is capped at 80 words and 1,200 UTF-8 bytes and ends at a word boundary.
    Only a single token larger than the byte cap is cut, at a grapheme boundary.
    """

    text = _normalise_space(rebuild_abstract(index))
    if not text:
        return None, "unavailable"
    words = text.split(" ")
    truncated = len(words) > EXCERPT_MAX_WORDS
    kept = words[:EXCERPT_MAX_WORDS]
    while kept and len(" ".join(kept).encode("utf-8")) > EXCERPT_MAX_BYTES:
        kept.pop()
        truncated = True
    if kept:
        return " ".join(kept), "truncated" if truncated else "complete"
    return _grapheme_prefix(words[0], EXCERPT_MAX_BYTES), "truncated"


# ---------------------------------------------------------------------------
# Place rules
# ---------------------------------------------------------------------------

# (institution region value, country code) -> belongs to the place
PlaceRule = Callable[[str, str], bool]


def place_rules(regions: Iterable[Any]) -> list[tuple[str, PlaceRule]]:
    """Registry-region rules for every region with a predicate (planned country pages included).

    A predicate with institution region names uses the registry row rule (the same one
    ``normalize`` uses). A country-only predicate matches by country code.
    """

    rules: list[tuple[str, PlaceRule]] = []
    for region in regions:
        predicate = region.predicate
        if predicate is None or region.status == "retired":
            continue
        if predicate.institution_region_names:
            rules.append((region.slug, registry_row_matcher(region)))
        elif predicate.country_codes:
            countries = frozenset(code.upper() for code in predicate.country_codes)
            rules.append((region.slug, _country_rule(countries)))
    return rules


def _country_rule(countries: frozenset[str]) -> PlaceRule:
    def matches(_region_value: str, country: str) -> bool:
        return country.upper() in countries

    return matches


# ---------------------------------------------------------------------------
# Works
# ---------------------------------------------------------------------------


def _text(value: object) -> str:
    return _normalise_space(str(value or ""))


def _author_display_names(authorships: object) -> list[str]:
    """Bound author display names and remove contact emails before serialising the feed."""

    names: list[str] = []
    seen: set[str] = set()
    if not isinstance(authorships, list):
        return names
    for authorship in authorships:
        if not isinstance(authorship, Mapping):
            continue
        author = authorship.get("author")
        if not isinstance(author, Mapping):
            continue
        name = author.get("display_name")
        if not isinstance(name, str):
            continue
        without_email = redact_emails(name).replace("[email removed]", "")
        cleaned = _normalise_space(without_email).strip(" <>")[:AUTHOR_NAME_MAX].rstrip()
        key = cleaned.casefold()
        if cleaned and key not in seen:
            names.append(cleaned)
            seen.add(key)
        if len(names) >= AUTHOR_NAMES_MAX:
            break
    return names


def normalize_work(
    work: Mapping[str, Any],
    *,
    taxonomy: Mapping[str, Any],
    rules: Sequence[tuple[str, PlaceRule]],
    institution_regions: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """One slim alert record. Raw affiliation strings are never carried over.

    ``institution_regions`` maps an OpenAlex institution ID to its ``region`` (the OpenAlex
    ``geo.region`` value) and ``country_code``. It is needed for region rules that name a
    region within a country, because works do not carry geography below the country.
    """

    regions_by_id = institution_regions or {}
    title = _text(work.get("title") or work.get("display_name"))
    abstract_text = _normalise_space(rebuild_abstract(work.get("abstract_inverted_index")))
    excerpt, state = abstract_excerpt(work.get("abstract_inverted_index"))
    topic_names = [
        _text(topic.get("display_name"))
        for topic in work.get("topics") or []
        if isinstance(topic, Mapping) and _text(topic.get("display_name"))
    ]
    topic_ids, _facets = _taxonomy_tags(
        " ".join(part for part in (title, abstract_text) if part),
        topic_names,
        taxonomy,
        title=title,
    )

    author_ids: set[str] = set()
    institution_ids: set[str] = set()
    country_codes: set[str] = set()
    region_ids: set[str] = set()
    for authorship in work.get("authorships") or []:
        if not isinstance(authorship, Mapping):
            continue
        author = authorship.get("author")
        author_id = compact_id((author or {}).get("id") if isinstance(author, Mapping) else None)
        if author_id:
            author_ids.add(author_id)
        for institution in authorship.get("institutions") or []:
            if not isinstance(institution, Mapping):
                continue
            institution_id = compact_id(institution.get("id"))
            country = _text(institution.get("country_code")).upper()
            if institution_id:
                institution_ids.add(institution_id)
            if country:
                country_codes.add(country)
            known = regions_by_id.get(institution_id, {})
            region_value = _text(known.get("region")) if isinstance(known, Mapping) else ""
            known_country = _text(known.get("country_code")).upper() if known else ""
            place_country = known_country or country
            for slug, rule in rules:
                if rule(region_value, place_country):
                    region_ids.add(slug)

    location = work.get("primary_location")
    location = location if isinstance(location, Mapping) else {}
    source = location.get("source")
    source = source if isinstance(source, Mapping) else {}
    doi = _text(work.get("doi"))
    landing = _text(location.get("landing_page_url"))

    return {
        "id": compact_id(work.get("id")),
        "title": title,
        "publication_date": _text(work.get("publication_date")) or None,
        "topic_ids": sorted(set(topic_ids)),
        "country_codes": sorted(country_codes),
        "region_ids": sorted(region_ids),
        "author_ids": sorted(author_ids),
        "author_names": _author_display_names(work.get("authorships")),
        "institution_ids": sorted(institution_ids),
        "source_id": compact_id(source.get("id")) or None,
        "source_type": _text(source.get("type")) or None,
        "url": doi or landing or None,
        "abstract_excerpt": excerpt,
        "abstract_state": state,
    }


def collect_works(source: Any) -> tuple[list[dict[str, Any]], str]:
    """Follow cursors until none is returned. Returns ``(raw works, run status)``.

    ``source.get(cursor)`` returns one response body and raises ``FetchStop`` for an
    exhausted or partial stop. Any other exception ends the run as ``partial``.
    """

    works: list[dict[str, Any]] = []
    cursor = "*"
    while True:
        try:
            body = source.get(cursor)
        except FetchStop as stop:
            return _unique(works), stop.status
        except Exception:
            return _unique(works), "partial"
        works.extend(row for row in body.get("results") or [] if isinstance(row, Mapping))
        next_cursor = (body.get("meta") or {}).get("next_cursor")
        if not next_cursor:
            return _unique(works), "complete"
        cursor = str(next_cursor)


def _unique(works: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for work in works:
        work_id = compact_id(work.get("id"))
        if work_id and work_id not in seen:
            seen[work_id] = dict(work)
    return list(seen.values())


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------


def sources_url(ids: Sequence[str]) -> str:
    params = {
        "filter": "openalex:" + "|".join(ids),
        "per-page": SOURCE_BATCH,
        "select": SOURCE_FIELDS,
    }
    return f"{OPENALEX_BASE}/sources?{urlencode(params)}"


def _metric(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if value != value or value < 0 or value == float("inf"):
        return None
    return round(float(value), 3)


def _count(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def fetch_source_metrics(
    source_ids: Iterable[str], call: Callable[[str], Mapping[str, Any]]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Journal metrics for distinct source IDs, in batches of up to 100.

    A failed batch, or an ID the batch did not return, leaves its metrics null and is listed
    in the returned missing list.
    """

    ids = sorted(set(source_ids))
    records: dict[str, dict[str, Any]] = {
        sid: {
            "id": sid,
            "display_name": None,
            "type": None,
            "issn_l": None,
            "two_yr_mean_citedness": None,
            "h_index": None,
        }
        for sid in ids
    }
    missing: set[str] = set()
    for start in range(0, len(ids), SOURCE_BATCH):
        batch = ids[start : start + SOURCE_BATCH]
        try:
            body = call(sources_url(batch))
        except Exception:
            missing.update(batch)
            continue
        returned: set[str] = set()
        for row in body.get("results") or []:
            if not isinstance(row, Mapping):
                continue
            sid = compact_id(row.get("id"))
            if sid not in records:
                continue
            stats = (
                row.get("summary_stats") if isinstance(row.get("summary_stats"), Mapping) else {}
            )
            records[sid].update(
                display_name=_text(row.get("display_name")) or None,
                type=_text(row.get("type")) or None,
                issn_l=_text(row.get("issn_l")) or None,
                two_yr_mean_citedness=_metric(stats.get("2yr_mean_citedness")),
                h_index=_count(stats.get("h_index")),
            )
            returned.add(sid)
        missing.update(sid for sid in batch if sid not in returned)
    return [records[sid] for sid in ids], sorted(missing)


# ---------------------------------------------------------------------------
# Payload
# ---------------------------------------------------------------------------


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def checksum(works: Sequence[Mapping[str, Any]], sources: Sequence[Mapping[str, Any]]) -> str:
    """SHA-256 of the canonical JSON of the works and sources (``generated_at`` excluded)."""

    payload = canonical_json({"works": list(works), "sources": list(sources)})
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_payload(
    *,
    week_start: date,
    week_end: date,
    query_version: str,
    query_hash: str,
    taxonomy_version: str,
    status: str,
    works: Sequence[Mapping[str, Any]],
    sources: Sequence[Mapping[str, Any]],
    sources_missing: Sequence[str],
    generated_at: str,
) -> dict[str, Any]:
    if status not in RUN_STATUSES:
        raise ValueError(f"unknown run status: {status}")
    ordered_works = sorted((dict(work) for work in works), key=lambda work: work["id"])
    ordered_sources = sorted((dict(source) for source in sources), key=lambda s: s["id"])
    if status == "complete" and not ordered_works:
        status = "empty"
    return {
        "schema_version": SCHEMA_VERSION,
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "query_version": query_version,
        "query_hash": query_hash,
        "taxonomy_version": taxonomy_version,
        "status": status,
        "count": len(ordered_works),
        "checksum": checksum(ordered_works, ordered_sources),
        "generated_at": generated_at,
        "works": ordered_works,
        "sources": ordered_sources,
        "sources_missing": sorted(set(sources_missing)),
    }


def dumps_payload(payload: Mapping[str, Any]) -> bytes:
    """Deterministic bytes: sorted keys, two-space indent, UTF-8, LF newlines."""

    text = json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False)
    return (text + "\n").encode("utf-8")
