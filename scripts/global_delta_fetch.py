"""Fetch a resumable, private OpenAlex delta revision.

Prior IDs are rechecked in sorted batches from the persisted ``recheck_cursor``, wrapping
once when needed; each revision stores the first unchecked ID, or the starting ID after
full coverage. Partial progress gets a metadata-only revision when the data is unchanged,
so the cursor survives capped runs. Network and R2 operations are isolated behind injected
clients so tests can stay offline.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import sys
import tarfile
import urllib.error
import urllib.request
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from global_store_r2 import (  # noqa: E402
    _get_text,
    _private_prefix,
    put_mutable,
    revision_index,
    set_revision_pointers,
    upload_batch,
)

from atlas.ingest.global_delta import content_hash, short_work_id  # noqa: E402
from atlas.ingest.global_raw import (  # noqa: E402
    DEFAULT_CONFIG,
    DEFAULT_USAGE_LOG,
    _accounted,
    _daily_budget,
    build_global_url,
    query_hash,
)
from atlas.ingest.openalex import OPENALEX_BASE, _request_json, load_openalex_key  # noqa: E402
from atlas.query import load_query_config, openalex_filter, type_filters  # noqa: E402
from atlas.util.cost import ApiCostLogger  # noqa: E402

WEEKLY_CAP = Decimal(2000)
DAILY_HARD_CAP = Decimal(9500)
DAILY_HEADROOM = Decimal(2000)
UNKNOWN_RESERVE = Decimal(10)
ID_BATCH = 100


class DeltaError(RuntimeError):
    pass


class OpenAlexClient:
    """Small replaceable transport boundary; no requests happen at module import."""

    def __init__(self, run_id: str | None = None, usage_log: Path = DEFAULT_USAGE_LOG) -> None:
        self.run_id = run_id or (
            "global-delta-"
            + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            + "-"
            + uuid.uuid4().hex[:8]
        )
        self.usage_log = usage_log
        self.logger = ApiCostLogger(
            self.run_id,
            self.usage_log,
        )
        self.logger.__enter__()
        self._entered = True
        self.cost_per_credit_usd = _daily_budget("config/budget.yml").cost_per_credit_usd
        self.spent_credits = Decimal(0)
        self.weekly_remaining = Decimal(0)
        self.grant = Decimal(0)

    def _account_since(self, start: int) -> None:
        credits, _ = _accounted(self.logger, start, self.cost_per_credit_usd)
        self.spent_credits += credits
        if self.spent_credits > self.grant:
            raise DeltaError("reported OpenAlex credits exceeded the reserved grant")

    def close(self) -> None:
        if self._entered:
            self.logger.__exit__(None, None, None)
            self._entered = False

    def rate_limit(self, key: str) -> dict[str, Any]:
        request = urllib.request.Request(
            f"{OPENALEX_BASE}/rate-limit", headers={"Authorization": f"Bearer {key}"}
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
        if not isinstance(payload, dict) or not isinstance(payload.get("rate_limit"), dict):
            raise DeltaError("OpenAlex rate-limit telemetry is unavailable")
        self.logger.record_account_balance_snapshot(
            url=request.full_url, status_code=200, snapshot=payload["rate_limit"]
        )
        return payload["rate_limit"]

    def get_json(self, url: str, key: str) -> dict[str, Any]:
        # Disable the shared helper's implicit fallback: this workflow must check ALT allowance
        # separately after a primary 429 before switching accounts.
        import atlas.ingest.openalex as openalex_module

        work_path = urlsplit(url).path
        if "/works/" in work_path and work_path.rsplit("/", 1)[-1].startswith("W"):
            request_reserve = Decimal(0)
        elif "ids.openalex%3A" in url or "ids.openalex:" in url:
            request_reserve = Decimal(1)
        else:
            request_reserve = UNKNOWN_RESERVE
        if self.spent_credits + request_reserve > self.grant:
            raise DeltaError("request reservation would exceed the available credit grant")

        selected_var = (
            openalex_module.FALLBACK_KEY_VAR
            if key == os.environ.get("OPENALEX_API_KEY_ALT")
            else openalex_module.PRIMARY_KEY_VAR
        )
        prior_var = openalex_module._active_key_var
        alt_key = os.environ.get("OPENALEX_API_KEY_ALT")
        if selected_var == openalex_module.PRIMARY_KEY_VAR:
            os.environ.pop("OPENALEX_API_KEY_ALT", None)
        openalex_module._active_key_var = selected_var
        before = len(self.logger.request_metrics)
        try:
            body = _request_json(url, logger=self.logger, attempts=1)
            self._account_since(before)
            return body
        except openalex_module.OpenAlexRateLimitError:
            self._account_since(before)
            if selected_var == openalex_module.FALLBACK_KEY_VAR:
                raise
            if not alt_key:
                raise
            # The explicit second telemetry request is the required ALT allowance check.
            alt_rate = self.rate_limit(alt_key)
            alt_allowance = _credit_allowance(
                alt_rate, self.weekly_remaining, self.cost_per_credit_usd
            )
            if min(alt_allowance, self.grant - self.spent_credits) < UNKNOWN_RESERVE:
                raise DeltaError("ALT allowance check found insufficient credits")
            openalex_module._active_key_var = openalex_module.FALLBACK_KEY_VAR
            before_alt = len(self.logger.request_metrics)
            body = _request_json(url, logger=self.logger, attempts=1)
            self._account_since(before_alt)
            return body
        except Exception:
            self._account_since(before)
            raise
        finally:
            openalex_module._active_key_var = prior_var
            if alt_key and selected_var == openalex_module.PRIMARY_KEY_VAR:
                os.environ["OPENALEX_API_KEY_ALT"] = alt_key


def _date_chunks(start: date, end: date, days: int = 7) -> list[tuple[str, str]]:
    result = []
    cursor = start
    while cursor <= end:
        stop = min(cursor + timedelta(days=days - 1), end)
        result.append((cursor.isoformat(), stop.isoformat()))
        cursor = stop + timedelta(days=1)
    return result


def _revision_id(prefix: str, body: dict[str, Any], at: datetime) -> str:
    empty = {**body, "revision_id": ""}
    digest = hashlib.sha256(
        (json.dumps(empty, sort_keys=True, separators=(",", ":")) + "\n").encode()
    ).hexdigest()[:8]
    return f"{prefix}{at.strftime('%Y%m%dT%H%MZ')}-{digest}"


def _credit_allowance(
    rate: dict[str, Any],
    weekly_remaining: Decimal,
    cost_per_credit_usd: Decimal = Decimal("0.0001"),
) -> Decimal:
    try:
        used = Decimal(str(rate["credits_used"]))
        remaining = Decimal(str(rate["credits_remaining"]))
        daily_remaining = Decimal(str(rate["daily_remaining_usd"]))
    except (KeyError, ValueError, ArithmeticError) as error:
        raise DeltaError(
            "Rate-limit telemetry is missing valid credits_used/remaining fields"
        ) from error
    if min(used, remaining, daily_remaining) < 0:
        raise DeltaError("Rate-limit telemetry has negative values")
    return max(
        Decimal(0),
        min(
            weekly_remaining,
            remaining,
            daily_remaining / cost_per_credit_usd,
            DAILY_HARD_CAP - used - DAILY_HEADROOM,
        ),
    )


def _cost_log_spent(run_id: str, path: Path) -> Decimal | None:
    if not path.is_file():
        return None
    found = False
    spent = Decimal(0)
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if (
                not isinstance(row, dict)
                or row.get("run_id") != run_id
                or row.get("record_type") != "request"
                or row.get("endpoint_type") == "account_balance_snapshot"
            ):
                continue
            found = True
            if row.get("credits_known") is True:
                spent += Decimal(str(row.get("credits", 0)))
            elif row.get("status_code") == 429:
                spent += UNKNOWN_RESERVE
            else:
                return None
    return spent if found else None


def _reconcile_ledger(
    ledger: dict[str, Any], current_run_id: str, usage_log: Path
) -> tuple[list[dict[str, Any]], Decimal]:
    rows = ledger.get("reservations")
    if not isinstance(rows, list):
        # Older aggregate ledgers cannot be reconciled per run; treat both totals as spent.
        legacy_spent = Decimal(str(ledger.get("spent", 0))) + Decimal(
            str(ledger.get("reserved", 0))
        )
        rows = []
        if legacy_spent:
            rows.append(
                {
                    "run_id": "legacy-unattributed",
                    "reserved": float(legacy_spent),
                    "spent": float(legacy_spent),
                    "status": "closed",
                    "started_at": "legacy",
                }
            )
    normalized: list[dict[str, Any]] = []
    for reservation in rows:
        if not isinstance(reservation, dict):
            continue
        row = {
            "run_id": str(reservation["run_id"]),
            "reserved": float(reservation["reserved"]),
            "spent": float(reservation.get("spent", 0)),
            "status": reservation["status"],
            "started_at": str(reservation["started_at"]),
        }
        if "label" in reservation:
            row["label"] = reservation["label"]
        if row["status"] == "open" and row["run_id"] != current_run_id:
            actual = _cost_log_spent(row["run_id"], usage_log)
            row["spent"] = float(actual if actual is not None else Decimal(str(row["reserved"])))
            row["status"] = "closed"
        normalized.append(row)
    spent = sum(
        (
            Decimal(str(row["spent"]))
            for row in normalized
            if row["status"] == "closed" and row.get("label", "weekly") == "weekly"
        ),
        Decimal(0),
    )
    return normalized, spent


def _full_rebuild_reason(
    active_query: str | None, query_hash_value: str, has_current: bool
) -> str | None:
    if active_query and active_query != query_hash_value:
        return "query_hash_changed"
    if active_query is None or not has_current:
        return "missing_prior_state"
    return None


def _rate_calls(client: Any, primary: str, alt: str | None) -> tuple[dict[str, Any], str]:
    try:
        return client.rate_limit(primary), primary
    except urllib.error.HTTPError as error:
        if error.code != 429 or not alt:
            raise DeltaError("Primary rate-limit allowance check failed") from error
        # ALT is only eligible after 429 and gets its own independent telemetry check.
        return client.rate_limit(alt), alt


def _id_batch_url(ids: list[str]) -> str:
    params = {"filter": "ids.openalex:" + "|".join(ids), "per-page": 100}
    return f"{OPENALEX_BASE}/works?{urlencode(params)}"


def _membership_url(config: dict[str, Any], ids: list[str]) -> str:
    filters = [openalex_filter(config), *type_filters(config), "ids.openalex:" + "|".join(ids)]
    return f"{OPENALEX_BASE}/works?{urlencode({'filter': ','.join(filters), 'per-page': 100})}"


def _work_id(work: dict[str, Any]) -> str | None:
    return short_work_id(work.get("id"))


def _current_state(client: Any, qhash: str) -> tuple[dict[str, Any] | None, str | None]:
    current = _get_text(client, f"{_private_prefix(qhash)}/CURRENT")
    if not current:
        return None, None
    return revision_index(client, qhash, current), current


def _seed_baseline(
    client: Any, seed_prefix: str, qhash: str, *, with_hashes: bool = True
) -> dict[str, Any] | None:
    """Read seed state and page archives in archive-sized GETs, never per page/work.

    ``with_hashes=False`` (dry runs) reads only the state archive: enough for the window.

    Bootstrap downloads the state archive and each raw-page archive once, bounding
    R2 reads by the seed's archive count while deriving exact content hashes locally.
    """
    raw_index = client.get(f"{seed_prefix}/index.json")
    if raw_index is None:
        return None
    index = json.loads(raw_index)
    if index.get("schema") != "global-store.v1" or not isinstance(index.get("archives"), dict):
        return None
    members = index.get("members")
    if not isinstance(members, dict):
        return None
    state_member = "data/raw/openalex_global/state.json"
    state_info = members.get(state_member)
    if not isinstance(state_info, dict):
        return None
    state_archives = [name for name in index["archives"] if name.startswith("openalex-state-")]
    raw_archives = [name for name in index["archives"] if name.startswith("openalex-raw-")]
    if not state_archives or not raw_archives:
        return None

    def read_archive(name: str) -> bytes | None:
        info = index["archives"].get(name)
        if not isinstance(info, dict):
            return None
        body = client.get(f"{seed_prefix}/archives/{name}")
        if (
            body is None
            or len(body) != info.get("bytes")
            or hashlib.sha256(body).hexdigest() != info.get("sha256")
        ):
            return None
        return body

    state_body = None
    for archive_name in state_archives:
        state_archive = read_archive(archive_name)
        if state_archive is None:
            return None
        with tarfile.open(fileobj=io.BytesIO(state_archive), mode="r:gz") as archive:
            try:
                member = archive.getmember(state_member)
            except KeyError:
                continue
            stream = archive.extractfile(member)
            state_body = stream.read() if stream is not None else None
            break
    if state_body is None or hashlib.sha256(state_body).hexdigest() != state_info.get("sha256"):
        return None
    state = json.loads(state_body)
    if not isinstance(state, dict) or state.get("query_hash") != qhash:
        return {"query_hash": state.get("query_hash") if isinstance(state, dict) else None}
    slices = state.get("slices")
    if not isinstance(slices, dict):
        return None
    completed = [
        item.get("high_water_publication_date")
        for item in slices.values()
        if isinstance(item, dict)
        and item.get("done") is True
        and isinstance(item.get("high_water_publication_date"), str)
    ]
    if not completed:
        return None
    cutoff = max(completed)
    if not with_hashes:
        return {"query_hash": qhash, "completed_cutoff": cutoff, "state": {}}
    hashes: dict[str, str] = {}
    updated_dates: dict[str, str | None] = {}
    for archive_name in raw_archives:
        body = read_archive(archive_name)
        if body is None:
            return None
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
            for member in archive:
                if not member.isfile() or not member.name.startswith(
                    "data/raw/openalex_global/pages/"
                ):
                    continue
                stream = archive.extractfile(member)
                if stream is None:
                    return None
                for line_number, line in enumerate(gzip.decompress(stream.read()).splitlines()):
                    if line_number == 0:
                        try:
                            header = json.loads(line)
                        except (json.JSONDecodeError, UnicodeDecodeError):
                            return None
                        if header.get("record_type") == "page_header":
                            continue
                    try:
                        work = json.loads(line)
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        return None
                    work_id = _work_id(work) if isinstance(work, dict) else None
                    if work_id:
                        hashes[work_id] = content_hash(work)
                        updated_dates[work_id] = work.get("updated_date")
    return {
        "query_hash": qhash,
        "completed_cutoff": cutoff,
        "state": {"id_hashes": hashes, "updated_dates": updated_dates},
    }


def _collect_window(
    client: Any,
    config: dict[str, Any],
    start: date,
    end: date,
    key: str,
    cap: Decimal,
    *,
    dry_run: bool,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], Decimal]:
    found: dict[str, dict[str, Any]] = {}
    pages: list[dict[str, Any]] = []
    spent = Decimal(0)

    def fetch_range(lo: date, hi: date) -> None:
        nonlocal spent
        cursor = "*"
        local_pages: list[dict[str, Any]] = []
        expected_count: int | None = None
        while True:
            url = build_global_url(
                config, start_date=lo.isoformat(), end_date=hi.isoformat(), cursor=cursor
            )
            if dry_run:
                pages.append({"requested_url": url, "estimated_credits": 10, "works": []})
                return
            if spent + UNKNOWN_RESERVE > cap:
                raise DeltaError("credit reservation would exceed the available grant")
            try:
                body = client.get_json(url, key)
            except Exception as error:
                text = str(error).casefold()
                if cursor != "*" and "cursor" in text and ("expired" in text or "invalid" in text):
                    # Discard partial results and replay bounded date chunks.
                    for partial_page in local_pages:
                        for partial_work in partial_page["works"]:
                            partial_id = _work_id(partial_work)
                            if partial_id is not None:
                                found.pop(partial_id, None)
                    if lo == hi:
                        raise DeltaError("expired cursor could not replay within a one-day window")
                    half = max(1, (hi - lo).days // 2 + 1)
                    for chunk_start, chunk_end in _date_chunks(lo, hi, half):
                        fetch_range(date.fromisoformat(chunk_start), date.fromisoformat(chunk_end))
                    return
                raise
            rows = body.get("results")
            if not isinstance(rows, list):
                raise DeltaError("OpenAlex returned a partial page without a results list")
            meta = body.get("meta") if isinstance(body.get("meta"), dict) else {}
            if isinstance(meta.get("count"), int) and not isinstance(meta.get("count"), bool):
                expected_count = meta["count"]
            works = [row for row in rows if isinstance(row, dict) and _work_id(row)]
            for work in works:
                found[_work_id(work)] = work
            local_pages.append({"requested_url": url, "works": works, "meta": meta})
            spent += Decimal(10)
            cursor_next = meta.get("next_cursor")
            if not cursor_next:
                observed_count = sum(len(page["works"]) for page in local_pages)
                if expected_count is not None and observed_count != expected_count:
                    raise DeltaError("OpenAlex cursor window was incomplete")
                pages.extend(local_pages)
                return
            cursor = str(cursor_next)

    fetch_range(start, end)
    return found, pages, spent


def _page_tar(
    batch_id: str,
    pages: list[dict[str, Any]],
    query_version: str,
    qhash: str,
    fetched: str,
) -> bytes:
    output = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w") as archive:
            for i, page in enumerate(pages, 1):
                local = io.BytesIO()
                lines = [
                    json.dumps(
                        {
                            "record_type": "page_header",
                            "schema_version": 1,
                            "query_version": query_version,
                            "query_hash": qhash,
                            "batch_id": batch_id,
                            "requested_url": page["requested_url"],
                            "fetched_utc": fetched,
                            "page_index": i,
                            "meta": page.get("meta", {}),
                        },
                        sort_keys=True,
                    )
                ]
                lines.extend(
                    json.dumps(work, sort_keys=True, separators=(",", ":"))
                    for work in page["works"]
                )
                local.write(gzip.compress(("\n".join(lines) + "\n").encode(), mtime=0))
                info = tarfile.TarInfo(f"{i:05d}.jsonl.gz")
                info.size = local.tell()
                info.mtime = 0
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                info.mode = 0o644
                archive.addfile(info, io.BytesIO(local.getvalue()))
    return output.getvalue()


def _batch_id(pages: list[dict[str, Any]], at: datetime) -> str:
    digest = hashlib.sha256()
    for page in pages:
        # Hash JSONL work payloads; page headers are excluded because they carry batch_id.
        digest.update(page["requested_url"].encode("utf-8"))
        digest.update(b"\n")
        digest.update(
            json.dumps(page.get("meta", {}), sort_keys=True, separators=(",", ":")).encode("utf-8")
        )
        digest.update(b"\n")
        digest.update(b"\x00page\x00")
        for work in page["works"]:
            digest.update(json.dumps(work, sort_keys=True, separators=(",", ":")).encode("utf-8"))
            digest.update(b"\n")
    return f"b{at.strftime('%Y%m%dT%H%MZ')}-{digest.hexdigest()[:8]}"


def run_sweep(
    *,
    max_credits: int,
    openalex: Any,
    r2: Any,
    config_path: Path = DEFAULT_CONFIG,
    usage_log: Path = DEFAULT_USAGE_LOG,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Walk older publication dates without changing the weekly cutoff or removing IDs."""
    if max_credits <= 0:
        raise DeltaError("--max-credits must be positive")
    clock = now or datetime.now(UTC)
    config = load_query_config(config_path)
    qhash = query_hash(config)
    active_query = _get_text(r2, "shadow/ACTIVE_QUERY")
    if active_query is None:
        return {"status": "sweep_not_ready", "reason": "missing_prior_revision"}
    if active_query != qhash:
        return {"status": "sweep_not_ready", "reason": "query_hash_changed"}
    prior, parent = _current_state(r2, qhash)
    if prior is None or not prior.get("completed_cutoff"):
        return {"status": "sweep_not_ready", "reason": "missing_prior_revision"}
    old_state = prior.get("state", {})
    sweep = dict(old_state.get("sweep") or {})
    completed_at = sweep.get("completed_at")
    if completed_at and clock < datetime.fromisoformat(completed_at) + timedelta(days=90):
        return {"status": "sweep_complete", "revision_id": parent}
    starting_cycle = bool(completed_at or not sweep.get("next_date"))
    if starting_cycle:
        sweep = {
            "cycle_started_at": clock.isoformat(),
            "next_date": (
                date.fromisoformat(prior["completed_cutoff"]) - timedelta(days=30)
            ).isoformat(),
            "completed_at": None,
        }
    primary = os.environ.get("OPENALEX_API_KEY") or os.environ.get("OPEN_ALEX_API_KEY")
    if not primary:
        raise DeltaError("OPENALEX_API_KEY is not configured")
    alt = os.environ.get("OPENALEX_API_KEY_ALT")
    prefix = _private_prefix(qhash)
    week = clock.date().isocalendar()
    ledger_key = f"{prefix}/credits/{week.year}-W{week.week:02d}.json"
    ledger = json.loads(r2.get(ledger_key) or b'{"schema":"global-credit-ledger.v1"}')
    run_id = getattr(openalex, "run_id", None) or (
        "global-sweep-" + clock.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    )
    reservations, _ = _reconcile_ledger(ledger, run_id, usage_log)
    rate, active_key = _rate_calls(openalex, primary, alt)
    daily_budget = _daily_budget("config/budget.yml")
    available = _credit_allowance(rate, DAILY_HARD_CAP, daily_budget.cost_per_credit_usd)
    grant = min(Decimal(max_credits), available)
    if grant < UNKNOWN_RESERVE:
        return {"status": "sweep_no_capacity", "credits": 0}
    if isinstance(openalex, OpenAlexClient):
        openalex.weekly_remaining = DAILY_HARD_CAP
        openalex.grant = grant
    reservations.append(
        {
            "run_id": run_id,
            "reserved": float(grant),
            "spent": 0,
            "status": "open",
            "started_at": clock.isoformat(),
            "label": "sweep",
        }
    )
    ledger = {
        "schema": "global-credit-ledger.v1",
        "week": f"{week.year}-W{week.week:02d}",
        "reservations": reservations,
    }
    put_mutable(r2, ledger_key, (json.dumps(ledger, sort_keys=True) + "\n").encode())

    old_hashes = old_state.get("id_hashes", {})
    hashes = dict(old_hashes)
    dates = dict(old_state.get("updated_dates", {}))
    changed: dict[str, dict[str, Any]] = {}
    changed_urls: dict[str, str] = {}
    spent = Decimal(0)
    progress = False
    stopped: str | None = None
    floor = date(1900, 1, 1)
    next_date = date.fromisoformat(sweep["next_date"])
    while next_date >= floor and spent + UNKNOWN_RESERVE <= grant:
        range_days = 30 if next_date.year >= 1996 else 365
        lo = max(floor, next_date - timedelta(days=range_days - 1))
        hi = next_date
        range_pages: list[dict[str, Any]] = []
        range_spent = Decimal(0)
        range_error: Exception | None = None
        cursor: str | None = "*"
        while cursor and spent + range_spent + UNKNOWN_RESERVE <= grant:
            url = build_global_url(
                config, start_date=lo.isoformat(), end_date=hi.isoformat(), cursor=cursor
            )
            try:
                body = openalex.get_json(url, active_key)
                range_spent += UNKNOWN_RESERVE
                rows = body.get("results") if isinstance(body, dict) else None
                if not isinstance(rows, list):
                    raise DeltaError("OpenAlex returned a partial sweep page without results")
                meta = body.get("meta") if isinstance(body.get("meta"), dict) else {}
                works = [row for row in rows if isinstance(row, dict) and _work_id(row)]
                range_pages.append({"requested_url": url, "works": works})
                collected = sum(len(page["works"]) for page in range_pages)
                count = meta.get("count")
                known = isinstance(count, int) and not isinstance(count, bool)
                # The last full page still carries a cursor; the empty page behind it costs credits.
                cursor = None if known and collected == count else meta.get("next_cursor")
                if not cursor and known and collected != count:
                    raise DeltaError("OpenAlex sweep range was incomplete")
            except (DeltaError, RuntimeError, OSError) as error:
                range_error = error
                break
        spent += range_spent
        if range_error is not None and not progress:
            raise range_error
        if cursor or range_error is not None:
            # The range is replayed next run; its paid partial pages are never committed.
            stopped = str(range_error) if range_error is not None else None
            break
        for page in range_pages:
            for work in page["works"]:
                work_id = _work_id(work)
                new_hash = content_hash(work)
                if hashes.get(work_id) != new_hash:
                    changed[work_id] = work
                    changed_urls[work_id] = page["requested_url"]
                hashes[work_id] = new_hash
                dates[work_id] = work.get("updated_date")
        progress = True
        next_date = lo - timedelta(days=1)
        sweep["next_date"] = next_date.isoformat()
    if next_date < floor:
        sweep["completed_at"] = clock.isoformat()

    actual = _cost_log_spent(run_id, usage_log)
    if isinstance(openalex, OpenAlexClient) and openalex.spent_credits > 0:
        actual = openalex.spent_credits
    reported_spent = actual if actual is not None else spent
    own_row = reservations[-1]
    own_row["spent"] = float(reported_spent)
    own_row["status"] = "closed"
    put_mutable(r2, ledger_key, (json.dumps(ledger, sort_keys=True) + "\n").encode())
    if not progress and not starting_cycle:
        return {"status": "sweep_capped", "revision_id": parent, "credits": int(reported_spent)}

    batches = []
    if changed:
        # Restore overlays rows by ID, so a compact page per source URL is sufficient.
        by_url: dict[str, list[dict[str, Any]]] = {}
        for work_id in sorted(changed):
            by_url.setdefault(changed_urls[work_id], []).append(changed[work_id])
        pages = [
            {"requested_url": url, "works": rows[offset : offset + 100], "meta": {}}
            for url, rows in sorted(by_url.items())
            for offset in range(0, len(rows), 100)
        ]
        batch_id = _batch_id(pages, clock)
        batch_key = f"{prefix}/batches/{batch_id}.tar.gz"
        batch_clock = clock.replace(second=0, microsecond=0)
        batch = upload_batch(
            r2,
            batch_key,
            _page_tar(batch_id, pages, str(config["version"]), qhash, batch_clock.isoformat()),
        )
        batch.update({"pages": len(pages), "works": len(changed)})
        batches.append(batch)
    added = sorted(set(changed) - set(old_hashes))
    updated = sorted(set(changed) & set(old_hashes))
    state = {**old_state, "sweep": sweep, "id_hashes": hashes, "updated_dates": dates}
    state["updated_date_changes"] = sorted(
        work_id
        for work_id in dates.keys() & old_state.get("updated_dates", {}).keys()
        if dates[work_id] != old_state["updated_dates"][work_id]
    )
    index = {
        "schema": "global-revision.v1",
        "revision_id": "",
        "parent_revision": parent,
        "seed_prefix": prior["seed_prefix"],
        "query_hash": qhash,
        "sealed_through": prior["sealed_through"],
        "completed_cutoff": prior["completed_cutoff"],
        "batches": batches,
        "credits": {"spent": int(reported_spent), "reserved": int(grant)},
        "state": state,
    }
    revision = _revision_id("r", index, clock)
    index["revision_id"] = revision
    changes = {
        "schema": "global-changes.v1",
        "revision_id": revision,
        "parent_revision": parent,
        "full_rebuild_required": False,
        "reason": None,
        "added": added,
        "updated": updated,
        "removed": [],
        "counts": {"added": len(added), "updated": len(updated), "removed": 0},
    }
    set_revision_pointers(r2, qhash, index, changes, prior_revision=parent)
    return {
        "status": (
            "sweep_complete"
            if sweep["completed_at"]
            else "sweep_progress"
            if progress
            else "sweep_capped"
        ),
        "stopped": stopped,
        "revision_id": revision,
        "changes": changes,
        "credits": int(reported_spent),
    }


def run_delta(
    *,
    max_credits: int,
    dry_run: bool = False,
    openalex: Any | None = None,
    r2: Any | None = None,
    config_path: Path = DEFAULT_CONFIG,
    usage_log: Path = DEFAULT_USAGE_LOG,
    now: datetime | None = None,
) -> dict[str, Any]:
    if max_credits <= 0:
        raise DeltaError("--max-credits must be positive")
    if openalex is None or r2 is None:
        raise DeltaError("OpenAlex and R2 clients must be injected")
    clock = now or datetime.now(UTC)
    config = load_query_config(config_path)
    qhash = query_hash(config)
    active_query = _get_text(r2, "shadow/ACTIVE_QUERY")
    prior, parent = _current_state(r2, qhash)
    yesterday = clock.date() - timedelta(days=1)
    full_reason = _full_rebuild_reason(active_query, qhash, prior is not None)
    seed_prefix = prior.get("seed_prefix") if prior else None
    bootstrap_state = None
    bootstrap = False
    if not seed_prefix:
        latest = r2.get("seed/LATEST")
        if latest is not None:
            seed_prefix = latest.decode("utf-8").strip()
            if not seed_prefix or seed_prefix == "latest":
                seed_prefix = None
    if active_query is None and prior is None and seed_prefix:
        bootstrap_state = _seed_baseline(r2, seed_prefix, qhash, with_hashes=not dry_run)
        if bootstrap_state and bootstrap_state.get("query_hash") != qhash:
            full_reason = "query_hash_changed"
        elif bootstrap_state and bootstrap_state.get("completed_cutoff"):
            bootstrap = True
            full_reason = None
            start = max(
                date.fromisoformat(bootstrap_state["completed_cutoff"]) - timedelta(days=30),
                date(1900, 1, 1),
            )
        else:
            full_reason = "missing_prior_state"
    if full_reason == "query_hash_changed":
        start = yesterday
        prior = None
        parent = None
    elif full_reason == "missing_prior_state":
        start = yesterday
        prior = None
        parent = None
    elif prior is not None and prior.get("query_hash") != qhash:
        full_reason = "query_hash_changed"
        start = yesterday
    else:
        if not bootstrap:
            start = max(
                date.fromisoformat(prior["completed_cutoff"]) - timedelta(days=30),
                date(1900, 1, 1),
            )
    primary = os.environ.get("OPENALEX_API_KEY") or os.environ.get("OPEN_ALEX_API_KEY")
    if not primary:
        raise DeltaError("OPENALEX_API_KEY is not configured")
    if not seed_prefix and not dry_run:
        if latest is None:
            raise DeltaError("Cannot create a revision: seed/LATEST is missing")
        raise DeltaError("Cannot create a revision: seed/LATEST has no concrete seed prefix")
    alt = os.environ.get("OPENALEX_API_KEY_ALT")
    prefix = _private_prefix(qhash)
    week = clock.date().isocalendar()
    ledger_key = f"{prefix}/credits/{week.year}-W{week.week:02d}.json"
    ledger = json.loads(r2.get(ledger_key) or b'{"schema":"global-credit-ledger.v1"}')
    run_id = getattr(openalex, "run_id", None) or (
        "global-delta-" + clock.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    )
    reservations, ledger_spent = _reconcile_ledger(ledger, run_id, usage_log)
    weekly_remaining = max(Decimal(0), WEEKLY_CAP - ledger_spent)
    rate, active_key = _rate_calls(openalex, primary, alt)
    daily_budget = _daily_budget("config/budget.yml")
    available = _credit_allowance(rate, weekly_remaining, daily_budget.cost_per_credit_usd)
    grant = min(Decimal(max_credits), available)
    if isinstance(openalex, OpenAlexClient):
        openalex.weekly_remaining = weekly_remaining
        openalex.grant = grant
    chunks = _date_chunks(start, yesterday)
    if dry_run:
        return {
            "status": "estimate",
            "query_hash": qhash,
            "from": start.isoformat(),
            "through": yesterday.isoformat(),
            "windows": len(chunks),
            "max_credits": int(grant),
            "estimated_pages": len(chunks),
            "full_rebuild_required": bool(full_reason),
            "bootstrap": "seed" if bootstrap else None,
        }
    if grant <= 0:
        raise DeltaError("No credits remain after the weekly and daily reserve formulas")
    # Reserve before paid requests. An interrupted run keeps this reservation so a retry
    # cannot spend the same allowance twice.
    reservations.append(
        {
            "run_id": run_id,
            "reserved": float(grant),
            "spent": 0,
            "status": "open",
            "started_at": clock.isoformat(),
        }
    )
    ledger = {
        "schema": "global-credit-ledger.v1",
        "week": f"{week.year}-W{week.week:02d}",
        "reservations": reservations,
    }
    put_mutable(r2, ledger_key, (json.dumps(ledger, sort_keys=True) + "\n").encode())
    old_state = (prior or bootstrap_state or {}).get("state", {})
    old_hashes = old_state.get("id_hashes", {})
    works: dict[str, dict[str, Any]] = {}
    raw_pages: list[dict[str, Any]] = []
    spent = Decimal(0)
    for lo_text, hi_text in chunks:
        partial, pages, used = _collect_window(
            openalex,
            config,
            date.fromisoformat(lo_text),
            date.fromisoformat(hi_text),
            active_key,
            grant - spent,
            dry_run=False,
        )
        works.update(partial)
        raw_pages.extend(pages)
        spent += used
    # Recheck prior IDs in batches; missing results need singleton confirmation. Rotate
    # from the prior revision's cursor so a recurring credit cap cannot starve high IDs.
    removed: list[dict[str, Any]] = []
    work_sources: dict[str, str] = {}
    recheck_rows: set[str] = set()
    prior_ids = sorted(old_hashes)
    prior_cursor = old_state.get("recheck_cursor")
    start_offset = (
        next(
            (index for index, work_id in enumerate(prior_ids) if work_id >= prior_cursor),
            0,
        )
        if isinstance(prior_cursor, str)
        else 0
    )
    recheck_start = prior_ids[start_offset] if prior_ids else None
    recheck_order = prior_ids[start_offset:] + prior_ids[:start_offset]
    checked = 0
    wrapped = False
    suspects: set[str] = set()
    for offset in range(0, len(recheck_order), ID_BATCH):
        batch = recheck_order[offset : offset + ID_BATCH]
        if spent + 1 > grant:
            break
        requested_url = _id_batch_url(batch)
        response = openalex.get_json(requested_url, active_key)
        spent += Decimal(1)
        checked += len(batch)
        wrapped = start_offset > 0 and checked > len(prior_ids) - start_offset
        rows = response.get("results") if isinstance(response, dict) else None
        meta = response.get("meta") if isinstance(response, dict) else None
        if not isinstance(rows, list):
            continue
        if (
            isinstance(meta, dict)
            and isinstance(meta.get("count"), int)
            and meta["count"] != len(rows)
        ):
            continue
        returned = {_work_id(row): row for row in rows if isinstance(row, dict) and _work_id(row)}
        for old_id in batch:
            if old_id in returned:
                works[old_id] = returned[old_id]
                work_sources[old_id] = requested_url
                recheck_rows.add(old_id)
            else:
                suspects.add(old_id)
    recheck_cursor = recheck_order[checked] if checked < len(recheck_order) else recheck_start
    recheck = {
        "checked": checked,
        "total": len(prior_ids),
        "start": recheck_start,
        "wrapped": wrapped,
    }
    confirmed_removed: set[str] = set()
    query_exit_candidates: set[str] = set()
    for suspect in sorted(suspects):
        try:
            requested_url = f"{OPENALEX_BASE}/works/{suspect}"
            singleton = openalex.get_json(requested_url, active_key)
        except (RuntimeError, TimeoutError, ConnectionError, urllib.error.URLError) as error:
            if "HTTP 404" in str(error) or (
                isinstance(error, urllib.error.HTTPError) and error.code == 404
            ):
                removed.append({"id": suspect, "reason": "deleted", "alias_of": None})
                confirmed_removed.add(suspect)
                continue
            if (
                isinstance(error, TimeoutError | ConnectionError | urllib.error.URLError)
                or "timeout" in str(error).casefold()
                or "timed out" in str(error).casefold()
            ):
                continue
            raise
        if not isinstance(singleton, dict) or not _work_id(singleton):
            continue
        actual = _work_id(singleton)
        recheck_rows.add(actual)
        if actual != suspect:
            removed.append({"id": suspect, "reason": "merged", "alias_of": actual})
            confirmed_removed.add(suspect)
            works[actual] = singleton
            work_sources[actual] = requested_url
        elif singleton.get("is_retracted"):
            removed.append({"id": suspect, "reason": "retracted", "alias_of": None})
            confirmed_removed.add(suspect)
        else:
            works[actual] = singleton
            work_sources[actual] = requested_url
            query_exit_candidates.add(suspect)
    # Existing singleton records leave the active query only after a successful query+ID check.
    for offset in range(0, len(query_exit_candidates), ID_BATCH):
        batch = sorted(query_exit_candidates)[offset : offset + ID_BATCH]
        if spent + 1 > grant:
            break
        try:
            response = openalex.get_json(_membership_url(config, batch), active_key)
        except (RuntimeError, TimeoutError, ConnectionError):
            continue
        rows = response.get("results") if isinstance(response, dict) else None
        if not isinstance(rows, list):
            continue
        meta = response.get("meta")
        if (
            isinstance(meta, dict)
            and isinstance(meta.get("count"), int)
            and meta["count"] != len(rows)
        ):
            continue
        spent += Decimal(1)
        in_query = {_work_id(row) for row in rows if isinstance(row, dict) and _work_id(row)}
        for work_id in batch:
            if work_id not in in_query:
                removed.append({"id": work_id, "reason": "query_exit", "alias_of": None})
                confirmed_removed.add(work_id)
                works.pop(work_id, None)
    recheck_rows.intersection_update(works)
    current_hashes = {work_id: content_hash(work) for work_id, work in works.items()}
    for work_id in set(old_hashes) - set(current_hashes) - confirmed_removed:
        current_hashes[work_id] = old_hashes[work_id]
    current_dates = dict(old_state.get("updated_dates", {}))
    current_dates.update({work_id: work.get("updated_date") for work_id, work in works.items()})
    for work_id in confirmed_removed:
        current_dates.pop(work_id, None)
    added = sorted(set(current_hashes) - set(old_hashes))
    updated = sorted(
        work_id
        for work_id in set(current_hashes) & set(old_hashes)
        if current_hashes[work_id] != old_hashes[work_id]
    )
    updated_date_changes = sorted(
        work_id
        for work_id in set(current_dates) & set(old_state.get("updated_dates", {}))
        if current_dates[work_id] != old_state.get("updated_dates", {}).get(work_id)
    )
    alias_targets = {
        item["alias_of"]
        for item in removed
        if item.get("reason") == "merged" and item.get("alias_of")
    }
    # Only a real pre-fix revision needs healing; seed pages already match the seed hashes.
    persist_rule = (
        "heal-legacy" if prior is not None and "recheck_cursor" not in old_state else "changed"
    )
    persist_ids = set(added) | set(updated) | alias_targets
    if persist_rule == "heal-legacy":
        persist_ids.update(recheck_rows)
    # A removed ID (for example an alias target that also left the query) is never persisted.
    persist_ids -= confirmed_removed

    # The date-window pages contain query results, while recheck and singleton calls
    # can discover newer content or merge targets. Make the batch a complete source
    # for every changed ID and, once, for all rows checked against legacy state.
    occurrences: dict[str, list[tuple[int, int, dict[str, Any]]]] = {}
    for page_index, page in enumerate(raw_pages):
        for row_index, work in enumerate(page["works"]):
            work_id = _work_id(work)
            if work_id:
                occurrences.setdefault(work_id, []).append((page_index, row_index, work))
    replace_ids: set[str] = set()
    for work_id in sorted(persist_ids):
        work = works.get(work_id)
        if work is None:
            continue
        found = occurrences.get(work_id, [])
        if not found or any(existing != work for _, _, existing in found):
            replace_ids.add(work_id)
            if found:
                # Cursor paging can repeat a work with differing payloads; keep the window
                # page as its source when no recheck or singleton URL is recorded.
                work_sources.setdefault(work_id, raw_pages[found[0][0]]["requested_url"])
    if replace_ids:
        for page in raw_pages:
            page["works"] = [work for work in page["works"] if _work_id(work) not in replace_ids]

    # Deduplicate window results and any already present changed rows. Keep the
    # first occurrence unless the row was replaced above by the authoritative fetch.
    seen_page_ids: set[str] = set()
    for page in raw_pages:
        unique_works = []
        for work in page["works"]:
            work_id = _work_id(work)
            if work_id and work_id in seen_page_ids:
                continue
            if work_id:
                seen_page_ids.add(work_id)
            unique_works.append(work)
        page["works"] = unique_works

    synthetic_by_url: dict[str, list[dict[str, Any]]] = {}
    page_ids = {_work_id(work) for page in raw_pages for work in page["works"] if _work_id(work)}
    for work_id in sorted(persist_ids):
        if work_id in page_ids:
            continue
        work = works.get(work_id)
        if work is None:
            continue
        requested_url = work_sources.get(work_id)
        if requested_url is None:
            raise DeltaError(f"cannot persist changed work without a source URL: {work_id}")
        synthetic_by_url.setdefault(requested_url, []).append(work)
    synthetic_pages = []
    for requested_url in sorted(synthetic_by_url):
        rows = sorted(synthetic_by_url[requested_url], key=_work_id)
        for offset in range(0, len(rows), 100):
            synthetic_pages.append(
                {
                    "requested_url": requested_url,
                    "works": rows[offset : offset + 100],
                    "meta": {},
                }
            )
    synthetic_pages.sort(key=lambda page: _work_id(page["works"][0]))
    raw_pages.extend(synthetic_pages)
    persisted_ids = {
        _work_id(work) for page in raw_pages for work in page["works"] if _work_id(work)
    }
    missing_persisted = sorted(persist_ids - persisted_ids)
    if missing_persisted:
        raise DeltaError(
            "changed works are missing from raw pages: " + ", ".join(missing_persisted)
        )
    changes = {
        "schema": "global-changes.v1",
        "revision_id": "",
        "parent_revision": parent,
        "full_rebuild_required": bool(full_reason),
        "reason": full_reason,
        "added": added,
        "updated": updated,
        "removed": sorted(removed, key=lambda item: item["id"]),
        "counts": {"added": len(added), "updated": len(updated), "removed": len(removed)},
    }
    actual_spent = _cost_log_spent(run_id, usage_log)
    if isinstance(openalex, OpenAlexClient) and openalex.spent_credits > 0:
        actual_spent = openalex.spent_credits
    reported_spent = actual_spent if actual_spent is not None else spent
    if (
        not full_reason
        and not (added or updated or removed or updated_date_changes)
        and not (persist_rule == "heal-legacy" and recheck_rows)
        and (checked == 0 or checked == len(prior_ids) or recheck_cursor == prior_cursor)
    ):
        # A clean no-op closes its credit row but does not append duplicate raw pages or
        # create a new revision. CURRENT remains the verified revision already in place.
        own_row = next(row for row in reservations if row["run_id"] == run_id)
        own_row["spent"] = float(reported_spent)
        own_row["status"] = "closed"
        ledger["reservations"] = reservations
        put_mutable(r2, ledger_key, (json.dumps(ledger, sort_keys=True) + "\n").encode())
        no_change_document = {
            "schema": "global-changes.v1",
            "revision_id": parent,
            "parent_revision": parent,
            "full_rebuild_required": False,
            "reason": None,
            "added": [],
            "updated": [],
            "removed": [],
            "counts": {"added": 0, "updated": 0, "removed": 0},
        }
        return {
            "status": "no_changes",
            "revision_id": parent,
            "changes": no_change_document,
            "credits": int(reported_spent),
            "recheck": recheck,
        }
    batches = []
    if raw_pages:
        batch_id = _batch_id(raw_pages, clock)
        batch_key = f"{prefix}/batches/{batch_id}.tar.gz"
        batch_clock = clock.replace(second=0, microsecond=0)
        batch_tar = _page_tar(
            batch_id, raw_pages, str(config["version"]), qhash, batch_clock.isoformat()
        )
        batch = upload_batch(r2, batch_key, batch_tar)
        batch.update({"pages": len(raw_pages), "works": len(works)})
        batches.append(batch)
    state = {
        "cursors": {},
        "sweep": old_state.get("sweep", {}),
        "id_hashes": current_hashes,
        "updated_dates": current_dates,
        "updated_date_changes": updated_date_changes,
        "recheck_cursor": recheck_cursor,
        "recheck": recheck,
        "persist_rule": persist_rule,
    }
    index = {
        "schema": "global-revision.v1",
        "revision_id": "",
        "parent_revision": parent,
        "seed_prefix": seed_prefix,
        "query_hash": qhash,
        "sealed_through": yesterday.isoformat(),
        "completed_cutoff": yesterday.isoformat(),
        "batches": batches,
        "credits": {"spent": int(reported_spent), "reserved": int(grant)},
        "state": state,
    }
    revision = _revision_id("r", index, clock)
    index["revision_id"] = revision
    changes["revision_id"] = revision
    own_row = next(row for row in reservations if row["run_id"] == run_id)
    own_row["spent"] = float(reported_spent)
    own_row["status"] = "closed"
    ledger["reservations"] = reservations
    put_mutable(r2, ledger_key, (json.dumps(ledger, sort_keys=True) + "\n").encode())
    set_revision_pointers(r2, qhash, index, changes, prior_revision=parent)
    return {
        "status": "committed",
        "revision_id": revision,
        "changes": changes,
        "credits": int(reported_spent),
        "recheck": recheck,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-credits", type=int, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--sweep", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        load_openalex_key()
        from global_store_r2 import _client

        run_id = (
            "global-delta-"
            + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            + "-"
            + uuid.uuid4().hex[:8]
        )
        openalex = OpenAlexClient(run_id)
        try:
            if args.sweep:
                result = run_sweep(
                    max_credits=args.max_credits,
                    openalex=openalex,
                    r2=_client(ROOT / ".env"),
                )
            else:
                result = run_delta(
                    max_credits=args.max_credits,
                    dry_run=args.dry_run,
                    openalex=openalex,
                    r2=_client(ROOT / ".env"),
                )
        finally:
            openalex.close()
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (DeltaError, OSError, ValueError, RuntimeError) as error:
        print(f"global delta fetch: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
