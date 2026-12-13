"""Conservative, ledger-backed retirement of old region view objects in R2.

Retirement must run from one writer: the cloud job under a GitHub Actions
concurrency group, or the PC, never both. No further locking is used.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from atlas.publish.r2 import PublishError, R2Client, WriteBudget, utc_now
from atlas.publish.region_r2 import parse_manifest

LEDGER_KEY = "retire_ledger.json"
LEDGER_SCHEMA = "retire-ledger-v2"
RETENTION_EPOCH = datetime(2026, 12, 2, tzinfo=UTC)
_LEDGER_OBJECT_KEY = re.compile(r"views/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
_LEDGER_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z")
LedgerEntry = dict[str, str]


@dataclass(frozen=True)
class RetirePlan:
    deletes: tuple[str, ...]
    orphans: dict[str, LedgerEntry]
    new: tuple[str, ...]
    ledger_changed: bool
    live_manifest: bytes | None = None
    observed_at: datetime | None = None

    @property
    def tracked_count(self) -> int:
        return len(self.orphans)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _parse_timestamp(value: object, now: datetime | None = None) -> datetime:
    if not isinstance(value, str) or not _LEDGER_TIMESTAMP.fullmatch(value):
        raise ValueError
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo != UTC:
        raise ValueError
    return parsed


def _stamp(value: datetime) -> str:
    instant = value.astimezone(UTC)
    timespec = "microseconds" if instant.microsecond else "seconds"
    return instant.isoformat(timespec=timespec).replace("+00:00", "Z")


def _is_region_pointer(key: str) -> bool:
    return key in {"views/evidence_core.json", "views/evidence_heatmap.json"} or (
        key.startswith("views/")
        and "/" not in key[len("views/") :]
        and key.endswith("_summary.json")
        and len(key) > len("views/_summary.json")
    )


def parse_ledger(raw: bytes | None, *, now: datetime | None = None) -> dict[str, LedgerEntry]:
    """Parse the strict v2 UTC ledger; missing object is an empty ledger."""
    if raw is None:
        return {}
    try:
        data = json.loads(raw, object_pairs_hook=_unique_object)
        if not isinstance(data, dict) or set(data) != {"schema", "orphans"}:
            raise ValueError
        if data["schema"] != LEDGER_SCHEMA or not isinstance(data["orphans"], dict):
            raise ValueError
        parsed: dict[str, LedgerEntry] = {}
        for key, entry in data["orphans"].items():
            if (
                not isinstance(key, str)
                or not _LEDGER_OBJECT_KEY.fullmatch(key)
                or {".", ".."}.intersection(key.split("/"))
                or not isinstance(entry, dict)
                or set(entry) != {"since", "last_modified"}
            ):
                raise ValueError
            since = _parse_timestamp(entry["since"])
            _parse_timestamp(entry["last_modified"])
            parsed[key] = {"since": _stamp(since), "last_modified": entry["last_modified"]}
        return parsed
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        raise PublishError("Invalid R2 retirement ledger.") from None


def serialise_ledger(orphans: Mapping[str, LedgerEntry]) -> bytes:
    validated = parse_ledger(
        json.dumps({"schema": LEDGER_SCHEMA, "orphans": dict(orphans)}).encode()
    )
    return (
        json.dumps(
            {"schema": LEDGER_SCHEMA, "orphans": dict(sorted(validated.items()))},
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def plan_retirement(
    listed: list[tuple[str, datetime] | tuple[str, datetime, str]],
    local_keys: set[str] | frozenset[str],
    live_keys: set[str] | frozenset[str],
    ledger: Mapping[str, LedgerEntry],
    today: date,
    now: datetime,
    days: int,
    *,
    max_deletes: int | None = None,
) -> RetirePlan:
    """Plan age-based deletes, restarting clocks when objects change."""
    if days < 7:
        raise PublishError("Retirement age must be at least 7 days.")
    if now.tzinfo is None:
        raise PublishError("Retirement time must include a timezone.")
    instant = now.astimezone(UTC)
    if any(item[1].tzinfo is None for item in listed):
        raise PublishError("R2 listing contains a LastModified value without a timezone.")
    listed_map: dict[str, datetime] = {}
    listed_strings: dict[str, str] = {}
    for item in listed:
        key, modified = item[0], item[1]
        listed_map[key] = modified.astimezone(UTC)
        listed_strings[key] = item[2] if len(item) == 3 else _stamp(modified)
    listed_views = {
        key
        for key in listed_map
        if _LEDGER_OBJECT_KEY.fullmatch(key) and not {".", ".."}.intersection(key.split("/"))
    }
    live_views = {key for key in live_keys if key.startswith("views/")}
    if missing := live_views - listed_views:
        raise PublishError(f"R2 listing is incomplete for live key {min(missing)}.")

    # Reuse the strict parser to validate caller-provided entries and timestamp bounds.
    previous = parse_ledger(
        json.dumps({"schema": LEDGER_SCHEMA, "orphans": dict(ledger)}).encode(), now=instant
    )
    protected = set(local_keys) | set(live_keys)
    orphan_keys = sorted(key for key in listed_views if key not in protected)
    retained: dict[str, LedgerEntry] = {}
    new: list[str] = []
    for key in orphan_keys:
        modified = listed_map[key]
        observed = listed_strings[key]
        old = previous.get(key)
        if old is None or old["last_modified"] != observed:
            retained[key] = {"since": _stamp(instant), "last_modified": observed}
            new.append(key)
        else:
            since = _parse_timestamp(old["since"])
            invalid_clock = (
                since < RETENTION_EPOCH
                or since < listed_map[key]
                or since > instant + timedelta(minutes=5)
            )
            retained[key] = {
                "since": _stamp(instant if invalid_clock else since),
                "last_modified": observed,
            }

    orphan_pointers = {key for key in orphan_keys if _is_region_pointer(key)}
    eligible = []
    for key in orphan_keys:
        if key in {"manifest.json", LEDGER_KEY}:
            continue
        entry = retained[key]
        since = _parse_timestamp(entry["since"])
        if instant - since >= timedelta(days=days) and instant - listed_map[key] >= timedelta(days):
            eligible.append(key)

    pointer_deletes = [key for key in eligible if _is_region_pointer(key)]
    if pointer_deletes:
        # Persist a fresh dependency window before withdrawing any cached pointer.
        for key in orphan_keys:
            if key not in orphan_pointers:
                retained[key]["since"] = _stamp(instant)
        deletes = pointer_deletes
    elif orphan_pointers:
        # Keep dependencies while any stale pointer can still be served from cache.
        deletes = []
    else:
        deletes = eligible

    for key in deletes:
        retained.pop(key, None)
    if max_deletes is not None and (max_deletes < 0 or len(deletes) > max_deletes):
        raise PublishError(
            f"Retirement would exceed --max-deletes ({max_deletes:,}); region left untouched."
        )
    return RetirePlan(
        tuple(deletes),
        dict(sorted(retained.items())),
        tuple(new),
        dict(sorted(retained.items())) != dict(sorted(previous.items())),
    )


def prepare_retirement(
    client: R2Client,
    *,
    slug: str,
    local_keys: set[str] | frozenset[str],
    today: date,
    now: datetime | None = None,
    days: int,
    budget: WriteBudget,
    max_deletes: int | None = None,
) -> RetirePlan:
    """Read manifest, listing and ledger, then produce a safe plan."""
    raw_manifest = client.get_manifest()
    if raw_manifest is None:
        raise PublishError(f"Cannot retire {slug}: live R2 manifest is missing.")
    live_manifest = parse_manifest(raw_manifest, slug)
    raw_ledger = client.get(LEDGER_KEY)
    listed = client.list_keys_exact("views/", budget.reserve_attempt)
    # The retention clock starts when this region's listing is complete.
    observed_at = (now or utc_now()).astimezone(UTC)
    ledger = parse_ledger(raw_ledger, now=observed_at)
    plan = plan_retirement(
        listed,
        set(local_keys),
        set(live_manifest.objects),
        ledger,
        today,
        observed_at,
        days,
        max_deletes=max_deletes,
    )
    return RetirePlan(
        plan.deletes,
        plan.orphans,
        plan.new,
        plan.ledger_changed,
        live_manifest=raw_manifest,
        observed_at=observed_at,
    )


# A plan older than this at apply time is stale. Dependency clocks restart at observation, so the
# real margin is (retention - plan age) against the 1-hour pointer cache: 24 h of 30 days is safe,
# and an all-region run (about 15 minutes of listing) still applies.
MAX_PLAN_AGE = timedelta(hours=24)


def apply_retirement(
    client: R2Client,
    plan: RetirePlan,
    budget: WriteBudget,
    *,
    clock: Callable[[], datetime] = utc_now,
) -> None:
    """Persist retirement state safely, then withdraw keys after a manifest check."""
    if plan.deletes and (
        plan.observed_at is None or clock().astimezone(UTC) - plan.observed_at > MAX_PLAN_AGE
    ):
        raise PublishError("Retirement plan is stale or unstamped; region left untouched.")
    budget.preflight(len(plan.deletes) + int(plan.ledger_changed))
    pointer_deletes = tuple(key for key in plan.deletes if _is_region_pointer(key))
    if pointer_deletes and plan.ledger_changed:
        client.put(LEDGER_KEY, serialise_ledger(plan.orphans), budget.reserve_attempt)
    if plan.deletes:
        live_manifest = client.get_manifest()
        if live_manifest != plan.live_manifest:
            raise PublishError("Live R2 manifest changed during retirement; region left untouched.")
    for key in plan.deletes:
        client.delete(key, budget.reserve_attempt)
    if plan.ledger_changed and not pointer_deletes:
        client.put(LEDGER_KEY, serialise_ledger(plan.orphans), budget.reserve_attempt)


def retire_region(
    client: R2Client,
    *,
    slug: str,
    local_keys: set[str] | frozenset[str],
    today: date,
    now: datetime,
    days: int,
    budget: WriteBudget,
    apply: bool = False,
    max_deletes: int | None = None,
) -> RetirePlan:
    """Plan a region retirement and optionally apply it."""
    plan = prepare_retirement(
        client,
        slug=slug,
        local_keys=local_keys,
        today=today,
        now=now,
        days=days,
        budget=budget,
        max_deletes=max_deletes,
    )
    if apply:
        apply_retirement(client, plan, budget)
    return plan
