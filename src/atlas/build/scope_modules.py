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
PROVENANCE_KEYS = frozenset({"source_id", "name", "url", "checked_at", "basis", "citation"})
PRIVACY_KEYS = frozenset({"public_only", "contains_personal_data"})
MODULES = frozenset(MODULE_SECTIONS.values())
_SLUG_RE = re.compile(r"^[a-z][a-z0-9-]*$")
_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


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
            keys_at(item, ITEM_KEYS, path)
            if not isinstance(item, Mapping):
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
        elif category == "string" and value.strip().lower().startswith("http://"):
            problems.append(f"{path}: HTTP URLs are forbidden")
    return problems


def encode(payload: Mapping[str, Any]) -> str:
    """Serialize consistently with sorted mapping keys, UTF-8 text, LF and final newline."""
    return json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
