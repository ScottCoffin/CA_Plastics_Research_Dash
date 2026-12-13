"""Backup, verify, restore, and expire fixed-key region releases."""

from __future__ import annotations

import hashlib
import json
import re
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta

from atlas.publish.r2 import (
    DEFAULT_CEILING,
    MANIFEST_KEY,
    PublishError,
    R2Client,
    WriteBudget,
    _is_pointer,
    _publish_lock,
    load_credentials,
    utc_now,
)
from atlas.publish.region_r2 import (
    AGGREGATE_SCOPES,
    build_aggregate_manifest,
    build_aggregate_shared_manifest,
    build_manifest,
    parse_manifest,
)
from atlas.regions.atlas import REGISTRY_RELPATH
from atlas.regions.registry import load_registry

ID_RE = re.compile(r"[A-Za-z0-9._-]{1,64}\Z")
SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
SCHEMA = "region-backup.v1"


def validate_id(value):
    if not isinstance(value, str) or not ID_RE.fullmatch(value) or value in {".", ".."}:
        raise PublishError("Invalid release ID.")
    return value


def validate_slug(value, kind="region"):
    if kind not in {"region", "aggregate", "shared"} or not isinstance(value, str):
        raise PublishError(f"Invalid scope slug or kind: {value!r}.")
    if (value == "_shared") != (kind == "shared") or (
        kind != "shared" and not SLUG_RE.fullmatch(value)
    ):
        raise PublishError(f"Invalid region slug: {value!r}.")
    return value


def contained(key, prefix):
    """Validate every write or delete key against its authorized prefix."""
    if key.startswith("/") or any(part in {"", ".", ".."} for part in key.split("/")):
        raise PublishError("Invalid object key.")
    if not key.startswith(prefix.rstrip("/") + "/"):
        raise PublishError("Refusing object key outside the authorized prefix.")
    return key


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _prefix(release_id):
    return f"region-backups/{validate_id(release_id)}"


def _saved(release_id, slug, key):
    return contained(f"{_prefix(release_id)}/regions/{slug}/{key}", _prefix(release_id))


def _live(slug, key):
    return contained(f"regions/{slug}/{key}", f"regions/{slug}")


def _parallel(items, workers, fn):
    """Keep at most workers jobs in flight; stop scheduling on the first error."""
    if workers < 1:
        raise PublishError("--workers must be at least 1.")
    iterator = iter(items)
    if workers == 1:
        for item in iterator:
            fn(item)
        return
    stop = threading.Event()

    def run(item):
        if not stop.is_set():
            fn(item, stop)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = set()
        for _ in range(workers):
            try:
                pending.add(pool.submit(run, next(iterator)))
            except StopIteration:
                break
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                error = future.exception()
                if error is not None:
                    stop.set()
                    for outstanding in pending:
                        outstanding.cancel()
                    raise error
            for _ in done:
                try:
                    pending.add(pool.submit(run, next(iterator)))
                except StopIteration:
                    break


def _budget(counter, max_writes, clock, writes):
    if counter is None:
        raise PublishError("A write-counter path is required with --apply.")
    budget = WriteBudget(counter, DEFAULT_CEILING, max_writes, clock)
    budget.preflight(writes)
    mutex = threading.Lock()

    def charge():
        with mutex:
            budget.reserve_attempt()

    return charge


def read_index(client, release_id):
    raw = client.get(f"{_prefix(release_id)}/index.json")
    if raw is None:
        raise PublishError("Backup index is missing.")
    try:
        index = json.loads(raw)
        if (
            not isinstance(index, dict)
            or index.get("schema") != SCHEMA
            or index.get("release_id") != release_id
            or not isinstance(index.get("regions"), dict)
        ):
            raise ValueError
        datetime.fromisoformat(index["created_at"])
        for slug, row in index["regions"].items():
            if not isinstance(row, dict) or row.get("status") not in {"new", "backed_up"}:
                raise ValueError
            validate_slug(slug, row.get("kind"))
            if row["kind"] == "aggregate" and slug not in AGGREGATE_SCOPES:
                raise ValueError
            if not isinstance(row.get("added"), list):
                raise ValueError
            for key in row["added"]:
                _live(slug, key)
            if row["status"] == "new":
                if "keys" in row:
                    raise ValueError
                continue
            if not DIGEST_RE.fullmatch(row["old_manifest_sha256"]):
                raise ValueError
            if not isinstance(row.get("keys"), dict) or MANIFEST_KEY not in row["keys"]:
                raise ValueError
            for key, info in row["keys"].items():
                _saved(release_id, slug, key)
                _live(slug, key)
                if (
                    not isinstance(info, dict)
                    or not isinstance(info.get("sha256"), str)
                    or not DIGEST_RE.fullmatch(info["sha256"])
                    or type(info.get("bytes")) is not int
                    or info["bytes"] < 0
                ):
                    raise ValueError
        return index
    except (ValueError, TypeError, KeyError, AttributeError, PublishError):
        raise PublishError("Invalid backup index.") from None


def _check_copy(client, item, stop=None):
    source, info = item
    if stop is not None and stop.is_set():
        return
    raw = client.get(source)
    if raw is None or len(raw) != info["bytes"] or _hash(raw) != info["sha256"]:
        raise PublishError(f"Backup is incomplete or corrupted: {source}.")


def verify(*, client, release_id, workers=8):
    index = read_index(client, release_id)
    checks = []
    total_bytes = 0
    for slug, row in index["regions"].items():
        if row["status"] == "new":
            continue
        entry = row["keys"][MANIFEST_KEY]
        if entry["sha256"] != row["old_manifest_sha256"]:
            raise PublishError(f"Backup manifest is corrupted: {slug}.")
        raw = client.get(_saved(release_id, slug, MANIFEST_KEY))
        if raw is None or len(raw) != entry["bytes"] or _hash(raw) != entry["sha256"]:
            raise PublishError(f"Backup manifest is corrupted: {slug}.")
        old = parse_manifest(raw, slug)
        for key, info in row["keys"].items():
            total_bytes += info["bytes"]
            if key == MANIFEST_KEY:
                continue
            expected = old.objects.get(key)
            if expected is None or (expected.sha256, expected.bytes) != (
                info["sha256"],
                info["bytes"],
            ):
                raise PublishError(f"Backup index does not match its manifest: {slug}/{key}.")
            checks.append((_saved(release_id, slug, key), info))
    _parallel(checks, workers, lambda item, stop=None: _check_copy(client, item, stop))
    count = len(checks) + sum(r["status"] == "backed_up" for r in index["regions"].values())
    print(f"Backup verified: {count} objects, {total_bytes} bytes, 0 PUTs, 0 DELETEs")
    return index


def backup(
    *,
    client,
    release_id,
    root,
    regions=(),
    aggregates=(),
    aggregate_root=None,
    apply=False,
    counter=None,
    max_writes=None,
    workers=8,
    clock=utc_now,
):
    release_id = validate_id(release_id)
    selected = {validate_slug(slug): "region" for slug in regions}
    aggregate_slugs = [validate_slug(slug, "aggregate") for slug in aggregates]
    if len(selected) != len(regions) or len(set(aggregate_slugs)) != len(aggregate_slugs):
        raise PublishError("Scopes must be unique.")
    if set(aggregate_slugs) - AGGREGATE_SCOPES:
        raise PublishError("Unknown aggregate scope.")
    if aggregate_slugs and aggregate_root is None:
        raise PublishError("--aggregate-root is required with --aggregate.")
    if aggregate_slugs:
        selected["_shared"] = "shared"
        for slug in aggregate_slugs:
            if slug in selected:
                raise PublishError("Scopes must be unique.")
            selected[slug] = "aggregate"
    if not selected:
        raise PublishError("Select at least one scope.")
    if apply and counter is None:
        raise PublishError("A write-counter path is required with --apply.")
    with _publish_lock(counter) if apply and counter is not None else nullcontext():
        return _backup_locked(
            client,
            release_id,
            selected,
            root,
            aggregate_root,
            apply,
            counter,
            max_writes,
            workers,
            clock,
        )


def _backup_locked(
    client, release_id, selected, root, aggregate_root, apply, counter, max_writes, workers, clock
):
    index_key = f"{_prefix(release_id)}/index.json"
    if client.get(index_key) is not None:
        old = verify(client=client, release_id=release_id, workers=workers)
        if {slug: row["kind"] for slug, row in old["regions"].items()} != selected:
            raise PublishError(
                "Backup index already exists for a different region set; refusing to rewrite it."
            )
        print("Backup already complete: 0 PUTs, 0 DELETEs")
        return {"status": "already complete", **old}
    existing = {key for key, _ in client.list_keys(_prefix(release_id) + "/", lambda: None)}
    registry = load_registry(root / REGISTRY_RELPATH) if "region" in selected.values() else None
    rows = {}
    jobs = []
    manifest_jobs = []
    for slug, kind in selected.items():
        if kind == "region":
            region = registry.get(slug)
            if region is None or region.site_data_dir is None:
                raise PublishError(f"No region export is registered for {slug}.")
            local = build_manifest(root / region.site_data_dir, slug)
        elif kind == "shared":
            local = build_aggregate_shared_manifest(aggregate_root / "shared")
        else:
            local = build_aggregate_manifest(aggregate_root / slug, slug)
        live_raw = client.get(_live(slug, MANIFEST_KEY))
        if live_raw is None:
            rows[slug] = {"kind": kind, "status": "new", "added": sorted(local.objects)}
            continue
        old = parse_manifest(live_raw, slug)
        manifest_info = {"sha256": _hash(live_raw), "bytes": len(live_raw)}
        changed = sorted(
            key
            for key, info in local.objects.items()
            if key in old.objects and old.objects[key] != info
        )
        row = {
            "kind": kind,
            "status": "backed_up",
            "old_manifest_sha256": manifest_info["sha256"],
            "keys": {MANIFEST_KEY: manifest_info},
            "added": sorted(local.objects.keys() - old.objects.keys()),
        }
        rows[slug] = row
        manifest_jobs.append((slug, MANIFEST_KEY, live_raw, manifest_info))
        for key in changed:
            expected = old.objects[key]
            info = {"sha256": expected.sha256, "bytes": expected.bytes}
            row["keys"][key] = info
            jobs.append((slug, key, None, info))
    expected_keys = {_saved(release_id, slug, key) for slug, key, _, _ in manifest_jobs + jobs}
    if unexpected := existing - expected_keys:
        raise PublishError(f"Unexpected object in incomplete backup: {min(unexpected)}.")
    pending = [
        item
        for item in manifest_jobs + jobs
        if _saved(release_id, item[0], item[1]) not in existing
    ]
    total_bytes = sum(item[3]["bytes"] for item in manifest_jobs + jobs)
    count = len(manifest_jobs) + len(jobs)
    print(f"Backup plan: {count} objects, {total_bytes} bytes, {len(pending) + 1} PUTs, 0 DELETEs")
    if not apply:
        return {
            "status": "planned",
            "objects": len(manifest_jobs) + len(jobs),
            "bytes": total_bytes,
        }
    charge = _budget(counter, max_writes, clock, len(pending) + 1)
    for item in manifest_jobs:
        _backup_one(client, release_id, item, charge)
    _parallel(
        jobs, workers, lambda item, stop=None: _backup_one(client, release_id, item, charge, stop)
    )
    index = {
        "schema": SCHEMA,
        "created_at": clock().astimezone(UTC).isoformat(),
        "release_id": release_id,
        "regions": rows,
    }
    body = (json.dumps(index, sort_keys=True, separators=(",", ":")) + "\n").encode()
    client.put(contained(index_key, _prefix(release_id)), body, charge)
    return index


def _backup_one(client, release_id, item, charge, stop=None):
    slug, key, raw, info = item
    if stop is not None and stop.is_set():
        return
    destination = _saved(release_id, slug, key)
    if key != MANIFEST_KEY:
        raw = client.get(_live(slug, key))
        if raw is None or len(raw) != info["bytes"] or _hash(raw) != info["sha256"]:
            raise PublishError(f"Live object does not match its manifest: {slug}/{key}.")
    assert raw is not None  # noqa: S101 - manifest or verified live object supplies data
    prior = client.get(destination)
    if prior is not None:
        if len(prior) != info["bytes"] or _hash(prior) != info["sha256"]:
            raise PublishError(f"Existing backup differs: {destination}.")
        return
    if stop is not None and stop.is_set():
        return
    client.put(destination, raw, charge, metadata={"sha256": info["sha256"]})
    _check_copy(client, (destination, info), stop)


def restore(
    *,
    client,
    release_id,
    regions=None,
    apply=False,
    counter=None,
    max_writes=None,
    workers=8,
    clock=utc_now,
):
    if apply and counter is None:
        raise PublishError("A write-counter path is required with --apply.")
    with _publish_lock(counter) if apply and counter is not None else nullcontext():
        index = verify(client=client, release_id=release_id, workers=workers)
        selected = list(regions) if regions is not None else list(index["regions"])
        if len(set(selected)) != len(selected):
            raise PublishError("Regions must be unique.")
        skipped = []
        jobs = []
        old_manifests = {}
        for slug in selected:
            if slug not in index["regions"]:
                raise PublishError(f"Region is not in backup index: {slug}.")
            row = index["regions"][slug]
            validate_slug(slug, row["kind"])
            if row["status"] == "new":
                if regions is not None:
                    raise PublishError(f"Cannot restore {slug}: it was new at backup time.")
                skipped.append(slug)
                continue
            old_manifests[slug] = parse_manifest(
                client.get(_saved(release_id, slug, MANIFEST_KEY)), slug
            )
            jobs.extend((slug, key, info, row["kind"]) for key, info in row["keys"].items())
        if "_shared" not in selected and any(
            index["regions"][slug]["kind"] == "aggregate" for slug in selected
        ):
            print(
                "Warning: restoring an aggregate without _shared may leave references unresolved."
            )
        if skipped:
            print(f"Skipped new regions: {', '.join(skipped)}")
        total_bytes = sum(info["bytes"] for _, _, info, _ in jobs)
        print(
            f"Restore plan: {len(jobs)} objects, {total_bytes} bytes, {len(jobs)} PUTs, 0 DELETEs"
        )
        if not apply:
            return {"status": "planned", "objects": len(jobs), "skipped": skipped}
        charge = _budget(counter, max_writes, clock, len(jobs))
        leaves = [
            item
            for item in jobs
            if item[1] != MANIFEST_KEY and not _is_pointer(item[1], aggregate=item[3] != "region")
        ]
        pointers = [
            item
            for item in jobs
            if item[1] != MANIFEST_KEY and _is_pointer(item[1], aggregate=item[3] != "region")
        ]
        manifests = [item for item in jobs if item[1] == MANIFEST_KEY]
        # Readers may follow pointers across scopes, so restore every leaf before any
        # pointer, then publish manifests only after their referenced bytes are present.
        for batch in (leaves, pointers):
            _parallel(
                batch,
                workers,
                lambda item, stop=None: _restore_one(client, release_id, item, charge, stop),
            )
        for item in manifests:
            _restore_one(client, release_id, item, charge)
        restored = [(_live(slug, key), info) for slug, key, info, _ in jobs]
        _parallel(restored, workers, lambda item, stop=None: _check_live(client, item, stop))
        for slug, old in old_manifests.items():
            present = {key for key, _ in client.list_keys(f"regions/{slug}/", lambda: None)}
            missing = {_live(slug, key) for key in old.objects} - present
            if missing:
                raise PublishError(f"Restored release is missing old object: {min(missing)}.")
        return {"status": "restored", "objects": len(jobs), "skipped": skipped}


def _restore_one(client, release_id, item, charge, stop=None):
    slug, key, info, _kind = item
    if stop is not None and stop.is_set():
        return
    raw = client.get(_saved(release_id, slug, key))
    if raw is None or len(raw) != info["bytes"] or _hash(raw) != info["sha256"]:
        raise PublishError(f"Backup changed during restore: {slug}/{key}.")
    if stop is not None and stop.is_set():
        return
    client.put(_live(slug, key), raw, charge, metadata={"sha256": info["sha256"]})


def _check_live(client, item, stop=None):
    key, info = item
    if stop is not None and stop.is_set():
        return
    raw = client.get(key)
    if raw is None or len(raw) != info["bytes"] or _hash(raw) != info["sha256"]:
        raise PublishError(f"Restored release verification failed: {key}.")


def expire(
    *,
    client,
    older_than="14d",
    keep=(),
    apply=False,
    max_deletes=None,
    counter=None,
    max_writes=None,
    workers=8,
    clock=utc_now,
):
    match = re.fullmatch(r"([0-9]+)d", older_than)
    if not match or int(match.group(1)) < 14:
        raise PublishError("Backup retention cannot be shorter than 14d.")
    if apply and counter is None:
        raise PublishError("A write-counter path is required with --apply.")
    keep = {validate_id(rid) for rid in keep}
    with _publish_lock(counter) if apply and counter is not None else nullcontext():
        listing = [key for key, _ in client.list_keys("region-backups/", lambda: None)]
        roots = sorted({key.split("/", 2)[1] for key in listing if len(key.split("/")) > 2})
        indexed = []
        unreadable = []
        for rid in roots:
            try:
                index = read_index(client, rid)
                created = datetime.fromisoformat(index["created_at"])
                if created.tzinfo is None:
                    raise ValueError
                indexed.append((created, rid))
            except (PublishError, ValueError, KeyError):
                unreadable.append(rid)
        if unreadable:
            print(f"Unreadable indexes retained: {', '.join(unreadable)}")
        protected = keep | {rid for _, rid in sorted(indexed, reverse=True)[:2]}
        cutoff = clock() - timedelta(days=int(match.group(1)))
        expired = {rid for created, rid in indexed if created < cutoff and rid not in protected}
        deletes = []
        for rid in sorted(expired):
            prefix = _prefix(rid)
            keys = [contained(key, prefix) for key in listing if key.startswith(prefix + "/")]
            deletes.extend(key for key in keys if key != prefix + "/index.json")
            deletes.extend(key for key in keys if key == prefix + "/index.json")
        if max_deletes is not None and len(deletes) > max_deletes:
            raise PublishError("Backup expiry exceeds --max-deletes.")
        print(f"Expire plan: 0 objects, 0 bytes, 0 PUTs, {len(deletes)} DELETEs")
        if not apply:
            return {"status": "planned", "deletes": deletes, "unreadable": unreadable}
        charge = _budget(counter, max_writes, clock, len(deletes))
        for key in deletes:
            client.delete(key, charge)
        return {"status": "expired", "deletes": len(deletes), "unreadable": unreadable}


def make_client(root):
    return R2Client(load_credentials(root / ".env"), "")
