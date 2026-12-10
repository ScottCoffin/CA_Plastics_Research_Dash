"""Build deterministic, public module payloads for confirmed region.yml entries."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlsplit

from atlas.build.region_pages import PERSON_KEYS

SCHEMA_VERSION = "scope-module-v1"
MODULE_SECTIONS = {
    "monitoring": "monitoring",
    "funding": "funding",
    "policy": "policy",
    "resources": "resources",
}
TOP_LEVEL_KEYS = frozenset(
    {"schema_version", "scope", "module", "generated_at", "items", "provenance", "privacy"}
)
SCOPE_KEYS = frozenset({"slug", "name", "kind"})
ITEM_KEYS = frozenset({"id", "title", "url", "kind", "note", "jurisdiction", "source_ids"})
FUNDING_AWARD_ITEM_KEYS = frozenset(
    {
        "id",
        "title",
        "url",
        "source_ids",
        "start",
        "end",
        "recipient_state",
        "record_type",
        "funder",
        "recipient",
        "program",
        "fiscal_year",
        "amount",
        "currency",
        "amount_basis",
        "scope_basis",
        "plastic_related",
    }
)
PROVENANCE_KEYS = frozenset({"source_id", "name", "url", "checked_at", "basis", "citation"})
PRIVACY_KEYS = frozenset({"public_only", "contains_personal_data"})
MODULES = frozenset(MODULE_SECTIONS.values())
_SLUG_RE = re.compile(r"^[a-z][a-z0-9-]*$")
_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_EMAIL_RE = re.compile(r"(?i)(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def build_module_payloads(
    sections: Sequence[Mapping[str, Any]], scope: Mapping[str, Any]
) -> dict[str, dict[str, Any]]:
    """Return non-empty payloads; ``scope`` also supplies deterministic ``generated_at``.

    The input scope has ``slug``, ``name``, ``kind`` and ``generated_at``. The latter is
    copied into the envelope but is not part of its nested ``scope`` object.
    """
    slug = scope.get("slug")
    name = scope.get("name")
    kind = scope.get("kind")
    generated_at = scope.get("generated_at")
    source_id = f"region-yml:{slug}"
    grouped: dict[str, list[dict[str, Any]]] = {module: [] for module in MODULES}

    for section in sections:
        module = MODULE_SECTIONS.get(section.get("id"))
        if module is None:
            continue
        for item in section.get("items", []):
            if item.get("status") != "confirmed":
                continue
            url = item.get("url")
            if not isinstance(url, str) or not url.strip():
                continue
            grouped[module].append(
                {
                    "id": item.get("item_id"),
                    "title": item.get("name"),
                    "url": url,
                    "kind": item.get("kind"),
                    "note": item.get("note") or None,
                    "jurisdiction": name,
                    "source_ids": [source_id],
                }
            )

    provenance = [
        {
            "source_id": source_id,
            "name": f"Confirmed by a local ambassador (regions/{slug}/region.yml)",
            "url": None,
            "checked_at": None,
            "basis": "curated",
            "citation": None,
        }
    ]
    return {
        module: {
            "schema_version": SCHEMA_VERSION,
            "scope": {"slug": slug, "name": name, "kind": kind},
            "module": module,
            "generated_at": generated_at,
            "items": items,
            "provenance": provenance,
            "privacy": {"public_only": True, "contains_personal_data": False},
        }
        for module, items in grouped.items()
        if items
    }


def build_us_funding_payload(awards: Mapping[str, Any]) -> dict[str, Any] | None:
    """Map validated US plastic-related award records into the US Funding module."""
    if awards.get("schema_version") != "funding-awards-v1":
        raise ValueError("funding awards schema_version must be funding-awards-v1")
    generated_at = awards.get("generated_at")
    if not isinstance(generated_at, str) or not _TIMESTAMP_RE.fullmatch(generated_at):
        raise ValueError("funding awards generated_at must be a UTC timestamp ending in Z")
    rows = awards.get("rows")
    sources = awards.get("sources")
    if not isinstance(rows, list) or not isinstance(sources, Mapping):
        raise ValueError("funding awards must contain rows and sources")

    provenance_by_key: dict[str, dict[str, Any]] = {}
    for source_key, source in sources.items():
        if not isinstance(source, Mapping):
            continue
        source_id = source.get("source_id")
        if not isinstance(source_id, str) or not source_id:
            continue
        provenance_by_key[source_key] = {
            "source_id": source_id,
            "name": source.get("name"),
            "url": source.get("url") if _https_url(source.get("url"), nullable=True) else None,
            "checked_at": source.get("checked_date"),
            "basis": "award",
            "citation": source.get("citation"),
        }

    items: list[dict[str, Any]] = []
    referenced_sources: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        if row.get("recipient_country") != "US" or row.get("plastic_related") is not True:
            continue
        source_key = row.get("source")
        source = provenance_by_key.get(source_key) if isinstance(source_key, str) else None
        if source is None:
            continue
        source_ids = [source["source_id"]]
        item = {
            "id": row.get("id"),
            "title": row.get("title"),
            "url": row.get("url") if _https_url(row.get("url"), nullable=True) else None,
            "source_ids": source_ids,
            "start": row.get("start"),
            "end": row.get("end"),
            "recipient_state": row.get("recipient_state"),
            "record_type": row.get("record_type"),
            "funder": row.get("funder"),
            "recipient": row.get("recipient"),
            "program": row.get("program"),
            "fiscal_year": row.get("fiscal_year"),
            "amount": row.get("amount"),
            "currency": row.get("currency"),
            "amount_basis": row.get("amount_basis"),
            "scope_basis": row.get("scope_basis"),
            "plastic_related": row.get("plastic_related"),
        }
        if _validate_funding_award_item(item):
            continue
        items.append(item)
        referenced_sources.add(source_key)

    if not items:
        return None
    items.sort(
        key=lambda item: (
            -(item["fiscal_year"] if isinstance(item["fiscal_year"], int) else -1),
            item["id"],
        )
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "scope": {"slug": "united-states", "name": "United States", "kind": "country"},
        "module": "funding",
        "generated_at": generated_at,
        "items": items,
        "provenance": [provenance_by_key[key] for key in sorted(referenced_sources)],
        "privacy": {"public_only": True, "contains_personal_data": False},
    }


def _validate_funding_award_item(item: Mapping[str, Any]) -> list[str]:
    """Validate one awards-source item without imposing its shape on region.yml items."""
    problems: list[str] = []
    if set(item) != FUNDING_AWARD_ITEM_KEYS:
        problems.append("item keys do not match funding-award schema")
    for field in ("id", "title"):
        if not isinstance(item.get(field), str) or not item[field].strip():
            problems.append(f"{field} must be a non-empty string")
    if item.get("url") is not None and not _https_url(item.get("url")):
        problems.append("url must be null or an HTTPS URL")
    if (
        not isinstance(item.get("source_ids"), list)
        or not item.get("source_ids")
        or any(not isinstance(value, str) or not value for value in item["source_ids"])
    ):
        problems.append("source_ids must be a non-empty list of strings")
    for field in (
        "start",
        "end",
        "recipient_state",
        "funder",
        "recipient",
        "program",
        "currency",
        "amount_basis",
        "scope_basis",
    ):
        if item.get(field) is not None and not isinstance(item[field], str):
            problems.append(f"{field} must be a string or null")
    if item.get("record_type") not in {"award", "contract"}:
        problems.append("record_type must be award or contract")
    if item.get("fiscal_year") is not None and type(item["fiscal_year"]) is not int:
        problems.append("fiscal_year must be an integer or null")
    if item.get("amount") is not None and (
        isinstance(item["amount"], bool) or not isinstance(item["amount"], (int, float))
    ):
        problems.append("amount must be a number or null")
    if item.get("plastic_related") is not True:
        problems.append("plastic_related must be true")
    if any(isinstance(value, str) and _EMAIL_RE.search(value) for value in item.values()):
        problems.append("email-like text is forbidden")
    return problems


def _walk(value: Any, path: str = "$"):
    if isinstance(value, Mapping):
        for key, child in value.items():
            yield "key", path, str(key)
            yield from _walk(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _walk(child, f"{path}[{index}]")
    elif isinstance(value, str):
        yield "string", path, value


def _https_url(value: Any, *, nullable: bool = False) -> bool:
    if nullable and value is None:
        return True
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = urlsplit(value.strip())
    except ValueError:
        return False
    return parsed.scheme == "https" and bool(parsed.netloc)


def validate_payload(payload: Any) -> list[str]:
    """Return schema, URL, key allow-list and privacy problems (empty means valid)."""
    problems: list[str] = []
    if not isinstance(payload, Mapping):
        return ["payload must be an object"]

    def keys_at(value: Any, expected: frozenset[str], path: str) -> None:
        if not isinstance(value, Mapping):
            problems.append(f"{path} must be an object")
            return
        extra = set(value) - expected
        missing = expected - set(value)
        if extra:
            problems.append(f"{path} has unexpected keys: {sorted(extra)}")
        if missing:
            problems.append(f"{path} is missing keys: {sorted(missing)}")

    keys_at(payload, TOP_LEVEL_KEYS, "payload")
    if payload.get("schema_version") != SCHEMA_VERSION:
        problems.append(f"schema_version must be {SCHEMA_VERSION}")
    scope = payload.get("scope")
    keys_at(scope, SCOPE_KEYS, "scope")
    if isinstance(scope, Mapping):
        if not isinstance(scope.get("slug"), str) or not _SLUG_RE.fullmatch(scope["slug"]):
            problems.append("scope.slug must be a lowercase slug")
        for key in ("name", "kind"):
            if not isinstance(scope.get(key), str) or not scope[key].strip():
                problems.append(f"scope.{key} must be a non-empty string")
    if payload.get("module") not in MODULES:
        problems.append("module must be one of monitoring, funding, policy, resources")
    if not isinstance(payload.get("generated_at"), str) or not _TIMESTAMP_RE.fullmatch(
        payload["generated_at"] if isinstance(payload.get("generated_at"), str) else ""
    ):
        problems.append("generated_at must be a UTC timestamp ending in Z")

    items = payload.get("items")
    if not isinstance(items, list) or not items:
        problems.append("items must be a non-empty list")
    else:
        for index, item in enumerate(items):
            path = f"items[{index}]"
            if not isinstance(item, Mapping):
                problems.append(f"{path} must be an object")
                continue
            is_award = payload.get("module") == "funding" and "record_type" in item
            item_keys = FUNDING_AWARD_ITEM_KEYS if is_award else ITEM_KEYS
            keys_at(item, item_keys, path)
            if is_award:
                problems.extend(
                    f"{path}.{problem}" for problem in _validate_funding_award_item(item)
                )
                continue
            for field in ("id", "title", "kind", "jurisdiction"):
                if not isinstance(item.get(field), str) or not item[field].strip():
                    problems.append(f"{path}.{field} must be a non-empty string")
            if not _https_url(item.get("url")):
                problems.append(f"{path}.url must be a non-empty HTTPS URL")
            if item.get("note") is not None and not isinstance(item.get("note"), str):
                problems.append(f"{path}.note must be a string or null")
            if not isinstance(item.get("source_ids"), list) or not item.get("source_ids"):
                problems.append(f"{path}.source_ids must be a non-empty list")

    provenance = payload.get("provenance")
    if not isinstance(provenance, list) or not provenance:
        problems.append("provenance must be a non-empty list")
    else:
        source_ids: set[str] = set()
        for index, source in enumerate(provenance):
            path = f"provenance[{index}]"
            keys_at(source, PROVENANCE_KEYS, path)
            if not isinstance(source, Mapping):
                continue
            source_id = source.get("source_id")
            if not isinstance(source_id, str) or not source_id.strip():
                problems.append(f"{path}.source_id must be a non-empty string")
            else:
                source_ids.add(source_id)
            if not isinstance(source.get("name"), str) or not source["name"].strip():
                problems.append(f"{path}.name must be a non-empty string")
            if not _https_url(source.get("url"), nullable=True):
                problems.append(f"{path}.url must be null or an HTTPS URL")
            if source.get("checked_at") is not None and not isinstance(
                source.get("checked_at"), str
            ):
                problems.append(f"{path}.checked_at must be a string or null")
            if source.get("basis") not in {"curated", "dataset", "award", "official_record"}:
                problems.append(f"{path}.basis is invalid")
            if source.get("citation") is not None and not isinstance(source.get("citation"), str):
                problems.append(f"{path}.citation must be a string or null")
        if isinstance(items, list):
            for index, item in enumerate(items):
                if not isinstance(item, Mapping) or not isinstance(item.get("source_ids"), list):
                    continue
                if any(source_id not in source_ids for source_id in item["source_ids"]):
                    problems.append(f"items[{index}].source_ids references unknown provenance")

    privacy = payload.get("privacy")
    keys_at(privacy, PRIVACY_KEYS, "privacy")
    if isinstance(privacy, Mapping) and privacy != {
        "public_only": True,
        "contains_personal_data": False,
    }:
        problems.append("privacy must declare public_only true and contains_personal_data false")

    for category, path, value in _walk(payload):
        if category == "key" and value.lower() in PERSON_KEYS:
            problems.append(f"{path}.{value}: person-level key is forbidden")
        elif category == "string":
            if value.strip().lower().startswith("http://"):
                problems.append(f"{path}: HTTP URLs are forbidden")
            if _EMAIL_RE.search(value):
                problems.append(f"{path}: email-like text is forbidden")
    return problems


def encode(payload: Mapping[str, Any]) -> str:
    """Serialize consistently with sorted mapping keys, UTF-8 text, LF and final newline."""
    return json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
