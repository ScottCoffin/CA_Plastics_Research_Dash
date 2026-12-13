"""Small structural checks for public JSON payload families."""

from __future__ import annotations

import fnmatch
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Contract:
    family: str
    path_glob: str
    marker_key: str | None
    marker_value: str | int | None
    required: dict[str, type]
    minimum_rows: tuple[str, int] | None = None
    top_level: type = dict


CONTRACTS = (
    Contract(
        "global explore",
        "global/explore.json",
        "schema_version",
        "global-explore-v1",
        {
            "grid": dict,
            "countries": list,
            "california": dict,
            "totals": dict,
            "trend_world": dict,
            "sample": dict,
        },
        ("countries", 1),
    ),
    Contract(
        "California open calls",
        "california/open_calls.json",
        "schema_version",
        "open-calls-v1",
        {"generated_at": str, "source_url": str, "licence": str, "calls": list},
    ),
    # The scheduled builds have not replaced the older committed index shape yet.
    Contract(
        "region authors index",
        "*/views/authors_index.json",
        "schema",
        "authors-index-pointer-v1",
        {"postings": dict, "years": list},
    ),
    Contract(
        "region authors summary",
        "*/views/authors_summary.json",
        "schema",
        1,
        {"count": int, "pageSize": int, "defaultSort": str, "facetCounts": dict, "top": list},
    ),
    Contract(
        "region institutions index",
        "*/views/institutions_index.json",
        None,
        None,
        {"tags": list, "rows": list},
    ),
    Contract("region author search", "*/views/authors_search.json", None, None, {}, top_level=list),
)


def validate_payload(family: str, payload: Any) -> tuple[list[str], list[str]]:
    """Return (errors, warnings); missing markers warn during scheduled data rollout."""
    contract = next((item for item in CONTRACTS if item.family == family), None)
    if contract is None:
        raise KeyError(f"unknown payload family: {family}")
    errors: list[str] = []
    warnings: list[str] = []
    if contract.top_level is list:
        if not isinstance(payload, list):
            return ["top level must be a list"], warnings
        return errors, warnings
    if not isinstance(payload, dict):
        return ["top level must be an object"], warnings
    if contract.marker_key:
        if contract.marker_key not in payload:
            warnings.append(f"marker missing: {contract.marker_key}")
        elif payload[contract.marker_key] != contract.marker_value:
            errors.append(f"{contract.marker_key} must be {contract.marker_value!r}")
    for key, expected in contract.required.items():
        if key not in payload:
            errors.append(f"missing required key: {key}")
        elif not isinstance(payload[key], expected) or (
            expected is int and isinstance(payload[key], bool)
        ):
            errors.append(f"{key} must be {expected.__name__}")
    if contract.minimum_rows:
        key, minimum = contract.minimum_rows
        if isinstance(payload.get(key), list) and len(payload[key]) < minimum:
            errors.append(f"{key} must contain at least {minimum} rows")
    return errors, warnings


def check_tree(root: Path) -> tuple[list[str], list[str]]:
    """Check matching public JSON files below root without printing payload data."""
    errors: list[str] = []
    warnings: list[str] = []
    seen: set[tuple[str, str]] = set()
    for path in sorted(root.rglob("*.json")):
        relative = path.relative_to(root).as_posix()
        for contract in CONTRACTS:
            if not fnmatch.fnmatchcase(relative, contract.path_glob):
                continue
            seen.add((contract.family, relative))
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                errors.append(f"{relative}: invalid or truncated JSON ({type(exc).__name__})")
                continue
            problems, notices = validate_payload(contract.family, payload)
            errors.extend(f"{relative}: {message}" for message in problems)
            warnings.extend(f"{relative}: {message}" for message in notices)
    for contract in CONTRACTS:
        if not any(family == contract.family for family, _ in seen):
            warnings.append(f"{contract.family}: no matching files under {root}")
    return errors, warnings
