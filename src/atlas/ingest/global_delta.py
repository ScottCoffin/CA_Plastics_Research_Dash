"""Shared helpers and local state for the private global delta refresh."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

DEFAULT_TOMBSTONES = Path("data/interim/global_refresh/tombstones.json")


def tombstone_path_for(raw_dir: str | Path) -> Path:
    raw = Path(raw_dir)
    return raw.parent.parent / "interim" / "global_refresh" / "tombstones.json"


def short_work_id(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip().rstrip("/").rsplit("/", 1)[-1].upper()
    return value if value.startswith("W") and value[1:].isdigit() else None


def content_hash(work: Mapping[str, Any]) -> str:
    """Hash OpenAlex content while excluding metadata that does not change content."""
    normalized = {key: value for key, value in work.items() if key != "updated_date"}
    encoded = json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def load_tombstones(path: str | Path = DEFAULT_TOMBSTONES) -> dict[str, dict[str, Any]]:
    source = Path(path)
    if not source.is_file():
        return {}
    payload = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema") != "global-tombstones.v1":
        raise ValueError(f"Invalid global tombstones file: {source}")
    removed = payload.get("removed")
    if not isinstance(removed, dict):
        raise ValueError(f"Invalid removed map in {source}")
    return {str(key).upper(): value for key, value in removed.items() if isinstance(value, dict)}


def canonical_work_id(value: object, removed: Mapping[str, Mapping[str, Any]]) -> str | None:
    """Return the canonical active ID, or None for a deleted/tombstoned work."""
    work_id = short_work_id(value)
    if work_id is None:
        return None
    seen: set[str] = set()
    while work_id in removed:
        if work_id in seen:
            raise ValueError(f"Tombstone alias cycle at {work_id}")
        seen.add(work_id)
        alias = short_work_id(removed[work_id].get("alias_of"))
        if alias is None:
            return None
        work_id = alias
    return work_id


def active_work(
    work: Mapping[str, Any], removed: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any] | None:
    """Copy a raw work with its canonical ID, dropping confirmed removals.

    Without tombstones, or for an ID that is not a canonical ``W...`` work ID, the work passes
    through unchanged, so builds without a delta keep their exact pre-slice-2 behaviour.
    """
    if not removed or short_work_id(work.get("id")) is None:
        return dict(work)
    canonical = canonical_work_id(work.get("id"), removed)
    if canonical is None:
        return None
    result = dict(work)
    result["id"] = f"https://openalex.org/{canonical}"
    ids = result.get("ids")
    if isinstance(ids, Mapping):
        result["ids"] = {**ids, "openalex": f"https://openalex.org/{canonical}"}
    return result
