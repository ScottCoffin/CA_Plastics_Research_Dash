"""Isolated, content-addressed publisher for global refresh trial releases."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from atlas.publish.r2 import PublishError

NAMESPACE_RE = re.compile(r"^(trial|test)-[0-9]+-[A-Za-z0-9._-]{1,64}$")
SCHEMA = "global-publish-ledger.v1"
PUBLISHER_SCHEMA = "global-shadow-publisher.v1"
PREFIX = "global-refresh/shadow/"
CLASS_A_LIMIT = 800_000
CLASS_B_LIMIT = 8_000_000
STORAGE_LIMIT = int(9.5 * 1_000_000_000)
LEDGER_BATCH_SIZE = 5000
LEDGER_BATCH_SECONDS = 30
JOB_LIMIT_SECONDS = 330 * 60


def validate_namespace(namespace: str) -> None:
    if NAMESPACE_RE.fullmatch(namespace) is None:
        raise PublishError("Invalid shadow namespace.")


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def release_id(revision_id: str, input_digest: str) -> str:
    return hashlib.sha256(f"{revision_id}|{input_digest}".encode()).hexdigest()


def idempotency_key(namespace: str, revision_id: str, input_digest: str) -> str:
    return hashlib.sha256(
        f"{namespace}|{revision_id}|{input_digest}|{PUBLISHER_SCHEMA}".encode()
    ).hexdigest()


@dataclass(frozen=True)
class Scope:
    name: str
    root: Path
    manifest: Any
    aggregate: bool = False


class ShadowPublisher:
    """Publish prepared RegionManifest scopes into one isolated namespace."""

    def __init__(
        self,
        client: Any,
        namespace: str,
        scopes: list[Scope],
        *,
        run_id: str,
        run_attempt: int,
        revision_id: str,
        input_digest: str,
        baseline: bool = False,
        max_writes: int | None = None,
        workers: int = 32,
        clock=lambda: datetime.now(UTC),
    ) -> None:
        validate_namespace(namespace)
        if not re.fullmatch(r"[0-9a-f]{64}", input_digest):
            raise PublishError("Invalid input digest.")
        if not isinstance(run_attempt, int) or run_attempt < 1:
            raise PublishError("Invalid shadow run attempt.")
        self.client = client
        self.namespace = namespace
        self.prefix = PREFIX + namespace + "/"
        self.scopes = scopes
        self.run_id = str(run_id)
        self.run_attempt = run_attempt
        self.revision_id = revision_id
        self.input_digest = input_digest
        self.baseline = baseline
        self.max_writes = max_writes
        if not isinstance(workers, int) or workers < 1:
            raise PublishError("Invalid shadow worker count.")
        self.workers = workers
        self._counter_lock = threading.Lock()
        self.clock = clock
        self.release_id = release_id(revision_id, input_digest)
        self.idempotency = idempotency_key(namespace, revision_id, input_digest)
        self.class_a = 0
        self.class_b = 0
        self.upload_bytes = 0
        self.puts = {"objects": 0, "manifests": 0, "release_index": 0, "ledger": 0, "head": 0}

    def _parallel(self, items, function, phase: str):
        """Run bounded calls and yield each completion on the consuming thread."""
        items = tuple(items)
        futures = {}
        done = 0
        last_progress = time.monotonic()
        phase_started = last_progress
        self._phase_started = phase_started
        total = len(items)
        failed = False
        first_error = None
        with ThreadPoolExecutor(max_workers=self.workers) as pool:

            def fill():
                while not failed and len(futures) < self.workers:
                    index = next_index[0]
                    if index >= total:
                        break
                    future = pool.submit(function, items[index])
                    futures[future] = index
                    next_index[0] += 1

            next_index = [0]
            fill()
            while futures:
                completed, _ = wait(tuple(futures), return_when=FIRST_COMPLETED)
                for future in completed:
                    item = items[futures.pop(future)]
                    try:
                        result = future.result()
                    except BaseException as exc:
                        failed = True
                        first_error = first_error or exc
                        for queued in futures:
                            queued.cancel()
                    else:
                        done += 1
                        now = time.monotonic()
                        if done == total or now - last_progress >= 60:
                            elapsed = int(now - phase_started)
                            print(
                                f"Shadow {phase}: {done}/{total} elapsed={elapsed}s",
                                flush=True,
                            )
                            last_progress = now
                        yield item, result
                if not failed:
                    fill()
            if first_error is not None:
                raise first_error

    def _key(self, key: str) -> str:
        if not key or key.startswith("/") or ".." in key.split("/") or "\\" in key:
            raise PublishError("Unsafe shadow key.")
        full = self.prefix + key
        if not full.startswith(PREFIX + self.namespace + "/"):
            raise PublishError("Unsafe shadow key.")
        return full

    def _get(self, key: str) -> bytes | None:
        def charge() -> None:
            with self._counter_lock:
                self.class_b += 1

        result = self.client._request("GET", self._key(key), before_request=charge)
        return result if isinstance(result, bytes) else None

    def _head(self, key: str) -> dict[str, str] | None:
        def charge() -> None:
            with self._counter_lock:
                self.class_b += 1

        result = self.client._request("HEAD", self._key(key), before_request=charge)
        return result if isinstance(result, dict) else None

    def _put(self, key: str, body: bytes, *, etag: str | None = None, absent=False) -> None:
        headers = {"If-None-Match": "*"} if absent else {"If-Match": etag} if etag else {}
        full_key = self._key(key)

        def charge() -> None:
            with self._counter_lock:
                self.class_a += 1
                self.upload_bytes += len(body)
                if "/objects/" in full_key or "/failed/" in full_key:
                    self.puts["objects"] += 1
                elif "/manifests/" in full_key:
                    self.puts["manifests"] += 1
                elif "/releases/" in full_key:
                    self.puts["release_index"] += 1
                elif full_key.endswith("/ledger.json"):
                    self.puts["ledger"] += 1
                elif full_key.endswith("/HEAD"):
                    self.puts["head"] += 1

        try:
            self.client._request(
                "PUT", self._key(key), body, before_put=charge, extra_headers=headers
            )
        except LeaseConflict:
            if absent and ("/objects/" in full_key or "/manifests/" in full_key):
                if self._get(key) == body:
                    return
            raise
        except PublishError as exc:
            if "HTTP 409" in str(exc) or "HTTP 412" in str(exc):
                if absent and ("/objects/" in full_key or "/manifests/" in full_key):
                    if self._get(key) == body:
                        return
                raise LeaseConflict("Conditional shadow write conflict.") from None
            raise

    def _load_ledger(self) -> tuple[dict[str, Any], str | None]:
        body = self._get("ledger.json")
        headers = self._head("ledger.json")
        etag = headers.get("etag") if headers else None
        if body is None:
            return self._new_ledger(), None
        try:
            value = json.loads(body)
            if (
                not isinstance(value, dict)
                or value.get("schema") != SCHEMA
                or value.get("namespace") != self.namespace
                or value.get("schema_version") != 1
                or not isinstance(value.get("runs"), list)
                or not isinstance(value.get("storage_bytes"), int)
                or value["storage_bytes"] < 0
                or value.get("current_release_id") is not None
                and not isinstance(value.get("current_release_id"), str)
                or value.get("prior_verified_release_id") is not None
                and not isinstance(value.get("prior_verified_release_id"), str)
            ):
                raise ValueError
            for row in value["runs"]:
                if (
                    not isinstance(row, dict)
                    or not isinstance(row.get("idempotency_key"), str)
                    or row.get("status")
                    not in {"planned", "uploading", "verified", "handed_off", "failed"}
                ):
                    raise ValueError
            return value, etag
        except (ValueError, TypeError, AttributeError):
            raise PublishError("Malformed shadow publish ledger.") from None

    def _new_ledger(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "schema_version": 1,
            "namespace": self.namespace,
            "created_at": self.clock().astimezone(UTC).isoformat(),
            "current_release_id": None,
            "prior_verified_release_id": None,
            "retention_deadline": None,
            "storage_bytes": 0,
            "oldest_eligible_release": None,
            "runs": [],
        }

    def _save_ledger(self, ledger: dict[str, Any], etag: str | None) -> str:
        for run in ledger.get("runs", []):
            run["verified_keys"].sort()
        ledger["updated_at"] = self.clock().astimezone(UTC).isoformat()
        self._put("ledger.json", canonical(ledger), etag=etag, absent=etag is None)
        result = self._head("ledger.json")
        if result is None or not result.get("etag"):
            raise PublishError("Shadow ledger write could not be verified.")
        return result["etag"]

    def run(self, *, apply: bool) -> dict[str, Any]:
        # Build all planned bytes locally and validate key containment before any remote write.
        objects: dict[str, tuple[bytes, str, str]] = {}
        manifests: dict[str, bytes] = {}
        for scope in self.scopes:
            prefix = f"aggregates/{scope.name}" if scope.aggregate else f"regions/{scope.name}"
            object_prefix = "shared" if scope.aggregate and scope.name == "shared" else prefix
            entries = {}
            for rel, info in sorted(scope.manifest.objects.items()):
                body = (scope.root / rel).read_bytes()
                digest = hashlib.sha256(body).hexdigest()
                if digest != info.sha256 or len(body) != info.bytes:
                    raise PublishError(f"Local shadow object checksum mismatch: {scope.name}/{rel}")
                object_key = f"{object_prefix}/objects/{digest}"
                self._key(object_key)
                objects[object_key] = (body, digest, scope.name)
                entries[rel] = {"key": object_key, "sha256": digest, "bytes": len(body)}
            manifest_body = canonical(
                {"schema": "global-shadow-manifest.v1", "scope": scope.name, "objects": entries}
            )
            manifest_hash = hashlib.sha256(manifest_body).hexdigest()
            manifests[f"{prefix}/manifests/{manifest_hash}.json"] = manifest_body
        for key in manifests:
            self._key(key)
        self._key(f"releases/{self.release_id}.json")
        # Forecast writes plus verification, ledger, release and HEAD; quota stops precede writes.
        existing_head = self._get("HEAD")
        initial_head_meta = self._head("HEAD")
        existing_release = None
        if existing_head:
            try:
                existing_release = json.loads(existing_head).get("release_id")
            except (ValueError, AttributeError):
                raise PublishError("Malformed shadow HEAD.") from None
        ledger, ledger_etag = self._load_ledger()
        # HEAD is authoritative after an interrupted pointer or ledger write.
        ledger_needs_reconciliation = ledger.get("current_release_id") != existing_release
        if ledger_needs_reconciliation:
            ledger["current_release_id"] = existing_release
        oldrun = next(
            (
                row
                for row in reversed(ledger["runs"])
                if row.get("idempotency_key") == self.idempotency
            ),
            None,
        )
        unchanged = False
        if existing_release:
            release_body = self._get(f"releases/{existing_release}.json")
            try:
                unchanged = bool(
                    release_body
                    and json.loads(release_body).get("release_id") == self.release_id
                    and json.loads(release_body).get("input_digest") == self.input_digest
                )
            except (ValueError, AttributeError):
                raise PublishError("Malformed shadow release index.") from None
        if unchanged:
            # A pointer alone cannot prove a replay: check every referenced key.
            def present(key):
                return self._head(key) is not None

            keys = [*objects, *manifests]
            for key, exists in self._parallel(keys, present, "replay inventory"):
                if not exists:
                    raise PublishError(f"Shadow replay is missing a referenced key: {key}")
            if oldrun is not None and oldrun.get("status") != "verified":
                oldrun["status"] = "verified"
                oldrun["completed_at"] = self.clock().astimezone(UTC).isoformat()
                ledger_needs_reconciliation = True
            if ledger_needs_reconciliation:
                ledger_etag = self._save_ledger(ledger, ledger_etag)
            return self._report("noop", verified_applied_release=True)

        def scan_object(row):
            key, (_, digest, _) = row
            actual = self._head(key)
            if actual is None:
                return True
            found = self._get(key)
            return found is None or hashlib.sha256(found).hexdigest() != digest

        pending_object_keys = [
            key
            for (key, _), pending in self._parallel(
                list(objects.items()), scan_object, "pending-object scan"
            )
            if pending
        ]
        pending_object_keys.sort()
        manifest_meta: dict[str, tuple[dict[str, str] | None, bytes | None]] = {}

        def scan_manifest(row):
            key, body = row
            headers = self._head(key)
            prior = self._get(key) if headers is not None else None
            return headers, prior

        manifest_meta.update(
            {
                key: value
                for (key, _), value in self._parallel(
                    list(manifests.items()), scan_manifest, "manifest scan"
                )
            }
        )
        pending_manifest_keys = [
            key
            for key, (headers, prior) in manifest_meta.items()
            if headers is None or prior != manifests[key]
        ]
        pending_manifest_keys.sort()
        manifest_puts = len(pending_manifest_keys)
        release = canonical(
            {
                "schema": "global-shadow-release.v1",
                "release_id": self.release_id,
                "namespace": self.namespace,
                "revision_id": self.revision_id,
                "input_digest": self.input_digest,
                "manifests": [
                    {"key": self._key(k), "sha256": hashlib.sha256(body).hexdigest()}
                    for k, body in sorted(manifests.items())
                ],
            }
        )
        release_key = f"releases/{self.release_id}.json"
        existing_release_index = self._get(release_key)
        if existing_release_index is not None and existing_release_index != release:
            raise PublishError("Shadow release index conflicts with this candidate.")
        release_puts = int(existing_release_index is None)
        pending_count = len(pending_object_keys)
        batch_saves = (pending_count + LEDGER_BATCH_SIZE - 1) // LEDGER_BATCH_SIZE
        time_saves = (JOB_LIMIT_SECONDS + LEDGER_BATCH_SECONDS - 1) // LEDGER_BATCH_SECONDS
        ledger_writes = 3 + min(pending_count, batch_saves + time_saves)
        planned_a = len(pending_object_keys) + manifest_puts + release_puts + ledger_writes + 1
        planned_b = (
            self.class_b
            + 3 * len(pending_object_keys)
            + len(objects)
            + len(manifests)
            + ledger_writes
            + 1  # ledger verification HEADs and release verification GET
        )
        added_storage = (
            sum(len(objects[key][0]) for key in pending_object_keys)
            + sum(len(manifests[key]) for key in pending_manifest_keys)
            + (len(release) if release_puts else 0)
        )
        storage = int(ledger.get("storage_bytes", 0)) + added_storage
        projected_gb_month = storage / 1_000_000_000
        planned_upload_bytes = (
            added_storage
            + (len(canonical(ledger)) + 512 * len(objects)) * ledger_writes
            + len(canonical({"release_id": self.release_id}))
        )
        if (
            planned_a > CLASS_A_LIMIT
            or planned_b > CLASS_B_LIMIT
            or projected_gb_month > 9.5
            or (self.max_writes is not None and planned_a > self.max_writes)
        ):
            return self._report(
                "quota_stop",
                planned={
                    "objects": len(pending_object_keys),
                    "manifests": manifest_puts,
                    "release_index": release_puts,
                    "ledger": ledger_writes,
                    "head": 1,
                },
                class_a=planned_a,
                class_b=planned_b,
                upload_bytes=planned_upload_bytes,
            )
        if not apply:
            return self._report(
                "planned",
                planned={
                    "objects": len(pending_object_keys),
                    "manifests": manifest_puts,
                    "release_index": release_puts,
                    "ledger": ledger_writes,
                    "head": 1,
                },
                class_a=planned_a,
                class_b=planned_b,
                upload_bytes=planned_upload_bytes,
            )
        if oldrun is not None and str(oldrun.get("run_attempt")) != str(self.run_attempt):
            oldrun["status"] = "failed"
            oldrun["last_error_code"] = "interrupted_retry"
            oldrun["completed_at"] = self.clock().astimezone(UTC).isoformat()
            oldrun = None
        run = oldrun or {
            "run_id": self.run_id,
            "run_attempt": self.run_attempt,
            "revision_id": self.revision_id,
            "query_hash": None,
            "input_digest": self.input_digest,
            "build_digest": self.input_digest,
            "release_id": self.release_id,
            "idempotency_key": self.idempotency,
            "status": "planned",
            "created_at": self.clock().astimezone(UTC).isoformat(),
            "expected": {},
            "verified_keys": [],
            "put_attempts": {"class_a": 0, "class_b": 0},
            "last_error_code": None,
        }
        ledger["runs"].append(run) if oldrun is None else None
        run["status"] = "uploading"
        for key, (body, digest, _) in objects.items():
            run["expected"][self._key(key)] = {"sha256": digest, "bytes": len(body)}
        ledger_etag = self._save_ledger(ledger, ledger_etag)
        checkpoint_at = self.clock()
        since_checkpoint = 0
        time_checkpoints = 0
        verified_set = set(run["verified_keys"])
        try:

            def upload_one(key):
                body, digest, _ = objects[key]
                actual = self._head(key)
                if actual:
                    current = self._get(key)
                    if current is None or hashlib.sha256(current).hexdigest() != digest:
                        quarantine = (
                            f"failed/{self.run_id}-{self.run_attempt}/{key.rsplit('/', 1)[-1]}"
                        )
                        self._put(quarantine, current or b"", absent=True)
                        run["last_error_code"] = "checksum_mismatch"
                        raise PublishError(
                            "Shadow object checksum mismatch quarantined; publish stopped."
                        )
                    wrote = False
                else:
                    self._put(key, body, absent=True)
                    check = self._get(key)
                    if check is None or hashlib.sha256(check).hexdigest() != digest:
                        raise PublishError("Uploaded shadow object checksum verification failed.")
                    wrote = True
                return self._key(key), wrote

            completed: dict[str, tuple[str, bool]] = {}
            completed_lock = threading.Lock()
            accounted: set[str] = set()
            try:

                def tracked_upload(key):
                    result = upload_one(key)
                    with completed_lock:
                        completed[key] = result
                    return result

                uploads = self._parallel(pending_object_keys, tracked_upload, "upload and verify")
                try:
                    for key, (verified_key, wrote) in uploads:
                        if verified_key not in verified_set:
                            run["verified_keys"].append(verified_key)
                            verified_set.add(verified_key)
                        if wrote:
                            run["put_attempts"]["class_a"] += 1
                        accounted.add(key)
                        since_checkpoint += 1
                        timed = (
                            self.clock() - checkpoint_at
                        ).total_seconds() >= LEDGER_BATCH_SECONDS and time_checkpoints < time_saves
                        if since_checkpoint >= LEDGER_BATCH_SIZE or timed:
                            ledger_etag = self._save_ledger(ledger, ledger_etag)
                            checkpoint_at = self.clock()
                            since_checkpoint = 0
                            if timed:
                                time_checkpoints += 1
                finally:
                    uploads.close()
            except (OSError, PublishError):
                # Generator close waits for in-flight calls; count only completions
                # not already consumed by the main thread.
                for key in pending_object_keys:
                    if key not in completed or key in accounted:
                        continue
                    verified_key, wrote = completed[key]
                    if verified_key not in verified_set:
                        run["verified_keys"].append(verified_key)
                        verified_set.add(verified_key)
                    run["put_attempts"]["class_a"] += int(wrote)
                raise
        except (OSError, PublishError):
            run["status"] = "failed"
            run["last_error_code"] = run.get("last_error_code") or "upload_failed"
            self._save_ledger(ledger, ledger_etag)
            raise
        if since_checkpoint:
            ledger_etag = self._save_ledger(ledger, ledger_etag)

        # Verify every object, including resume objects, before writing any manifest.
        def verify_object(row):
            key, (_, digest, _) = row
            check = self._get(key)
            if check is None or hashlib.sha256(check).hexdigest() != digest:
                raise PublishError("Shadow object checksum verification failed.")
            return self._key(key)

        for _, verified_key in self._parallel(
            list(objects.items()), verify_object, "final object verification"
        ):
            if verified_key not in verified_set:
                run["verified_keys"].append(verified_key)
                verified_set.add(verified_key)
        run["verified_keys"].sort()

        def write_manifest(row):
            key, body = row
            existing, prior = manifest_meta[key]
            if existing is None:
                self._put(key, body, absent=True)
            elif prior != body:
                self._put(key, body, etag=existing.get("etag"))

        list(self._parallel(list(manifests.items()), write_manifest, "manifest writes"))

        def verify_manifest(row):
            key, expected = row
            verified = self._get(key)
            if verified != expected:
                raise PublishError("Shadow manifest verification failed.")

        list(self._parallel(list(manifests.items()), verify_manifest, "manifest verification"))
        if existing_release_index is None:
            self._put(release_key, release, absent=True)
        if self._get(release_key) != release:
            raise PublishError("Shadow release index verification failed.")
        ledger["storage_bytes"] = storage
        ledger_etag = self._save_ledger(ledger, ledger_etag)
        try:
            self._put(
                "HEAD",
                canonical({"release_id": self.release_id}),
                etag=(initial_head_meta or {}).get("etag"),
                absent=initial_head_meta is None,
            )
        except (OSError, PublishError):
            run["status"] = "failed"
            run["last_error_code"] = "pointer_advance_failed"
            self._save_ledger(ledger, ledger_etag)
            raise
        ledger["prior_verified_release_id"] = existing_release
        ledger["current_release_id"] = self.release_id
        ledger["retention_deadline"] = (
            self.clock().astimezone(UTC) + timedelta(days=30)
        ).isoformat()
        run["status"] = "verified"
        run["completed_at"] = self.clock().astimezone(UTC).isoformat()
        self._save_ledger(ledger, ledger_etag)
        return self._report("verified", verified_applied_release=True)

    def rollback(self, release_id_to_restore: str | None = None) -> dict[str, Any]:
        """Verify a retained release and conditionally point shadow HEAD back to it."""
        ledger, ledger_etag = self._load_ledger()
        target = release_id_to_restore or ledger.get("prior_verified_release_id")
        if not isinstance(target, str) or not re.fullmatch(r"[0-9a-f]{64}", target):
            raise PublishError("No valid prior verified release is available for rollback.")
        if target not in {
            ledger.get("prior_verified_release_id"),
            ledger.get("current_release_id"),
        }:
            raise PublishError("Rollback target is not a retained verified release.")
        release_body = self._get(f"releases/{target}.json")
        if release_body is None:
            raise PublishError("Rollback release index is missing.")
        try:
            release = json.loads(release_body)
            manifests = release["manifests"]
            if release.get("release_id") != target or release.get("namespace") != self.namespace:
                raise ValueError
        except (ValueError, TypeError, KeyError):
            raise PublishError("Rollback release index is malformed.") from None
        for row in manifests:
            if not isinstance(row, dict) or not isinstance(row.get("key"), str):
                raise PublishError("Rollback release manifest reference is malformed.")
            key = row["key"]
            if not key.startswith(self.prefix):
                raise PublishError("Rollback release references a key outside its namespace.")
            relative = key[len(self.prefix) :]
            manifest_body = self._get(relative)
            if manifest_body is None or hashlib.sha256(manifest_body).hexdigest() != row.get(
                "sha256"
            ):
                raise PublishError("Rollback manifest verification failed.")
            try:
                manifest = json.loads(manifest_body)
                objects = manifest["objects"]
            except (ValueError, TypeError, KeyError):
                raise PublishError("Rollback manifest is malformed.") from None
            for item in objects.values():
                object_key = item.get("key")
                if not isinstance(object_key, str):
                    raise PublishError("Rollback manifest references a key outside its namespace.")
                object_key = self._key(object_key)
                object_body = self._get(object_key[len(self.prefix) :])
                if (
                    object_body is None
                    or hashlib.sha256(object_body).hexdigest() != item.get("sha256")
                    or len(object_body) != item.get("bytes")
                ):
                    raise PublishError("Rollback object verification failed.")
        prior_head = self._head("HEAD")
        self._put(
            "HEAD",
            canonical({"release_id": target}),
            etag=(prior_head or {}).get("etag"),
            absent=prior_head is None,
        )
        previous = ledger.get("current_release_id")
        ledger["current_release_id"] = target
        ledger["prior_verified_release_id"] = previous
        ledger["retention_deadline"] = (
            self.clock().astimezone(UTC) + timedelta(days=30)
        ).isoformat()
        self._save_ledger(ledger, ledger_etag)
        return self._report("verified")

    def _report(
        self,
        status: str,
        *,
        planned: dict[str, int] | None = None,
        class_a: int | None = None,
        class_b: int | None = None,
        upload_bytes: int | None = None,
        verified_applied_release: bool = False,
    ) -> dict[str, Any]:
        return {
            "schema": "global-shadow-plan.v1",
            "namespace": self.namespace,
            "release_id": self.release_id,
            "revision_id": self.revision_id,
            "input_digest": self.input_digest,
            "idempotency_key": self.idempotency,
            "baseline": self.baseline,
            "status": status,
            "verified_applied_release": verified_applied_release,
            "puts": dict(planned if planned is not None else self.puts),
            "class_a_attempts": self.class_a if class_a is None else class_a,
            "class_b_reads": self.class_b if class_b is None else class_b,
            "upload_bytes": self.upload_bytes if upload_bytes is None else upload_bytes,
            "live_keys_touched": 0,
        }


class LeaseConflict(PublishError):
    """A conditional ledger or HEAD update lost its compare-and-swap."""
