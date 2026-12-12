from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path

import pytest

from atlas.publish.r2 import ObjectInfo, PublishError
from atlas.publish.region_r2 import _manifest
from atlas.publish.shadow import LeaseConflict, Scope, ShadowPublisher, validate_namespace
from scripts.publish_region_r2 import _worker_count


class MemoryR2:
    def __init__(self):
        self.values: dict[str, bytes] = {}
        self.etags: dict[str, str] = {}
        self.put_keys: list[str] = []
        self.fail_after_first_object = False
        self.fail_head_put = False

    def get(self, key):
        return self.values.get(key)

    def head(self, key):
        if key not in self.values:
            return None
        return {"etag": self.etags[key]}

    def _request(
        self,
        method,
        key,
        body=b"",
        *,
        before_put=None,
        before_request=None,
        extra_headers=None,
    ):
        if method == "GET":
            if before_request:
                before_request()
            return self.values.get(key)
        if method == "HEAD":
            if before_request:
                before_request()
            if key not in self.values:
                return None
            return {"etag": self.etags[key]}
        if method != "PUT":
            raise AssertionError(method)
        if self.fail_head_put and key.endswith("/HEAD"):
            raise OSError("simulated HEAD failure")
        headers = extra_headers or {}
        if headers.get("If-None-Match") == "*" and key in self.values:
            raise PublishError("R2 PUT failed with HTTP 412.")
        if "If-Match" in headers and self.etags.get(key) != headers["If-Match"]:
            raise PublishError("R2 PUT failed with HTTP 412.")
        if before_put:
            before_put()
        self.values[key] = body
        self.etags[key] = hashlib.md5(body, usedforsecurity=False).hexdigest()  # nosec - fake ETag
        self.put_keys.append(key)
        if self.fail_after_first_object and "/objects/" in key:
            self.fail_after_first_object = False
            raise OSError("simulated interruption")
        return b""


def candidate(root: Path, body=b"alpha") -> Scope:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data/one.json").write_bytes(body)
    info = ObjectInfo(hashlib.sha256(body).hexdigest(), len(body))
    return Scope("sample-country", root / "data", _manifest("sample-country", {"one.json": info}))


def publisher(client, scope, *, baseline=False, digest="a" * 64, attempt=1, max_writes=None):
    return ShadowPublisher(
        client,
        "trial-1234-rev-abc",
        [scope],
        run_id="1234",
        run_attempt=attempt,
        revision_id="rev-abc",
        input_digest=digest,
        baseline=baseline,
        max_writes=max_writes,
    )


def test_baseline_uses_namespace_keys_and_publishes_head_last(tmp_path):
    client = MemoryR2()
    result = publisher(client, candidate(tmp_path), baseline=True).run(apply=True)
    assert result["status"] == "verified"
    assert result["puts"] == {
        "objects": 1,
        "manifests": 1,
        "release_index": 1,
        "ledger": 4,
        "head": 1,
    }
    assert all(
        key.startswith("global-refresh/shadow/trial-1234-rev-abc/") for key in client.put_keys
    )
    assert client.put_keys[-2].endswith("/HEAD")
    manifest_key = next(key for key in client.put_keys if "/manifests/" in key)
    release_key = next(key for key in client.put_keys if "/releases/" in key)
    assert client.put_keys.index(manifest_key) < client.put_keys.index(release_key)


def test_identical_repeat_is_noop_and_keeps_head(tmp_path):
    client = MemoryR2()
    scope = candidate(tmp_path)
    first = publisher(client, scope, baseline=True).run(apply=True)
    before = client.values[next(k for k in client.values if k.endswith("/HEAD"))]
    client.put_keys.clear()
    second = publisher(client, scope).run(apply=True)
    assert first["release_id"] == second["release_id"]
    assert second["status"] == "noop"
    assert second["puts"] == {
        "objects": 0,
        "manifests": 0,
        "release_index": 0,
        "ledger": 0,
        "head": 0,
    }
    assert client.put_keys == []
    assert client.values[next(k for k in client.values if k.endswith("/HEAD"))] == before


def test_identical_replay_scans_referenced_keys(tmp_path):
    client = MemoryR2()
    scope = candidate(tmp_path)
    publisher(client, scope).run(apply=True)
    object_key = next(key for key in client.values if "/objects/" in key)
    del client.values[object_key]
    with pytest.raises(PublishError, match="missing a referenced key"):
        publisher(client, scope).run(apply=False)
    assert not any(key.endswith("/HEAD") for key in client.put_keys[-1:])


def test_changed_object_writes_new_object_and_release_chain(tmp_path):
    client = MemoryR2()
    first_scope = candidate(tmp_path, b"alpha")
    publisher(client, first_scope, baseline=True).run(apply=True)
    client.put_keys.clear()
    changed = candidate(tmp_path, b"beta")
    result = publisher(client, changed, digest="b" * 64, attempt=2).run(apply=True)
    assert result["status"] == "verified"
    assert result["puts"]["objects"] == 1
    assert result["puts"]["manifests"] == 1
    assert result["puts"]["release_index"] == 1
    assert client.put_keys[-2].endswith("/HEAD")
    indexes = [value for key, value in client.values.items() if "/releases/" in key]
    assert len(indexes) == 2
    first_index, second_index = (json.loads(body) for body in indexes)
    assert first_index["manifests"][0]["key"] != second_index["manifests"][0]["key"]
    assert all(
        row["key"] in client.values
        for index in (first_index, second_index)
        for row in index["manifests"]
    )


def test_rollback_restores_prior_release_and_retained_manifest_set(tmp_path):
    client = MemoryR2()
    first_scope = candidate(tmp_path, b"alpha")
    first = publisher(client, first_scope, baseline=True).run(apply=True)
    second_scope = candidate(tmp_path, b"beta")
    publisher(client, second_scope, digest="b" * 64, attempt=2).run(apply=True)
    pub = publisher(client, second_scope, digest="b" * 64)
    before = json.loads(client.values[next(k for k in client.values if k.endswith("/HEAD"))])
    assert before["release_id"] != first["release_id"]
    result = pub.rollback()
    after = json.loads(client.values[next(k for k in client.values if k.endswith("/HEAD"))])
    assert result["status"] == "verified"
    assert after["release_id"] == first["release_id"]
    index = json.loads(
        client.values[
            f"global-refresh/shadow/trial-1234-rev-abc/releases/{first['release_id']}.json"
        ]
    )
    for row in index["manifests"]:
        assert row["key"] in client.values
        assert hashlib.sha256(client.values[row["key"]]).hexdigest() == row["sha256"]


def test_failed_head_keeps_prior_ledger_until_retry(tmp_path):
    client = MemoryR2()
    first = publisher(client, candidate(tmp_path, b"alpha")).run(apply=True)
    client.fail_head_put = True
    with pytest.raises(OSError, match="HEAD failure"):
        publisher(client, candidate(tmp_path, b"beta"), digest="b" * 64).run(apply=True)
    ledger_key = "global-refresh/shadow/trial-1234-rev-abc/ledger.json"
    ledger = json.loads(client.values[ledger_key])
    assert ledger["current_release_id"] == first["release_id"]
    assert ledger["prior_verified_release_id"] is None
    assert ledger["runs"][-1]["status"] != "verified"
    # Emulate a ledger written by the previous ordering before HEAD advanced.
    stale_release = publisher(client, candidate(tmp_path, b"beta"), digest="b" * 64).release_id
    ledger["current_release_id"] = stale_release
    ledger["prior_verified_release_id"] = first["release_id"]
    client.values[ledger_key] = json.dumps(ledger).encode()
    client.fail_head_put = False
    second = publisher(client, candidate(tmp_path, b"beta"), digest="b" * 64).run(apply=True)
    ledger = json.loads(client.values[ledger_key])
    assert ledger["current_release_id"] == second["release_id"]
    assert ledger["prior_verified_release_id"] == first["release_id"]


def test_rollback_updates_ledger_and_next_publish_chain(tmp_path):
    client = MemoryR2()
    first = publisher(client, candidate(tmp_path, b"alpha")).run(apply=True)
    publisher(client, candidate(tmp_path, b"beta"), digest="b" * 64).run(apply=True)
    publisher(client, candidate(tmp_path, b"beta"), digest="b" * 64).rollback()
    ledger_key = "global-refresh/shadow/trial-1234-rev-abc/ledger.json"
    ledger = json.loads(client.values[ledger_key])
    assert ledger["current_release_id"] == first["release_id"]
    third = publisher(client, candidate(tmp_path, b"gamma"), digest="c" * 64).run(apply=True)
    ledger = json.loads(client.values[ledger_key])
    assert ledger["prior_verified_release_id"] == first["release_id"]
    assert ledger["current_release_id"] == third["release_id"]


def test_baseline_ledger_writes_are_bounded(tmp_path, monkeypatch):
    root = tmp_path / "bulk"
    objects = {}
    for index in range(28_000):
        body = f"{index}".encode()
        name = f"{index:05}.json"
        objects[name] = ObjectInfo(hashlib.sha256(body).hexdigest(), len(body))
    monkeypatch.setattr(Path, "read_bytes", lambda path: str(int(path.stem)).encode())
    scope = Scope("sample-country", root, _manifest("sample-country", objects))
    client = MemoryR2()
    result = publisher(client, scope, baseline=True).run(apply=True)
    assert result["status"] == "verified"
    assert result["puts"]["objects"] == 28_000
    # 5,000-object batches cap this 28k-object run at twelve ledger saves.
    assert result["puts"]["ledger"] <= 12


def test_interrupted_object_upload_resumes_without_reupload_and_no_early_head(tmp_path):
    client = MemoryR2()
    client.fail_after_first_object = True
    scope = candidate(tmp_path)
    with pytest.raises(OSError, match="interruption"):
        publisher(client, scope, baseline=True).run(apply=True)
    assert not any(key.endswith("/HEAD") for key in client.values)
    object_puts = sum("/objects/" in key for key in client.put_keys)
    result = publisher(client, scope, baseline=True, attempt=2).run(apply=True)
    assert result["status"] == "verified"
    assert sum("/objects/" in key for key in client.put_keys) == object_puts
    ledger = json.loads(client.values["global-refresh/shadow/trial-1234-rev-abc/ledger.json"])
    assert [row["run_attempt"] for row in ledger["runs"]] == [1, 2]
    assert ledger["runs"][0]["status"] == "failed"
    assert ledger["runs"][1]["status"] == "verified"
    assert ledger["runs"][1]["verified_keys"]


def test_malformed_ledger_fails_without_writes(tmp_path):
    client = MemoryR2()
    client.values["global-refresh/shadow/trial-1234-rev-abc/ledger.json"] = b"{}"
    client.etags["global-refresh/shadow/trial-1234-rev-abc/ledger.json"] = "e"
    with pytest.raises(PublishError, match="Malformed shadow publish ledger"):
        publisher(client, candidate(tmp_path)).run(apply=True)
    assert client.put_keys == []


def test_concurrent_ledger_lease_returns_conflict(tmp_path):
    client = MemoryR2()
    client.values["global-refresh/shadow/trial-1234-rev-abc/ledger.json"] = json.dumps(
        {
            "schema": "global-publish-ledger.v1",
            "schema_version": 1,
            "namespace": "trial-1234-rev-abc",
            "created_at": "2026-12-01T00:00:00+00:00",
            "current_release_id": None,
            "prior_verified_release_id": None,
            "retention_deadline": None,
            "runs": [],
            "storage_bytes": 0,
            "oldest_eligible_release": None,
        }
    ).encode()
    client.etags["global-refresh/shadow/trial-1234-rev-abc/ledger.json"] = "stale"
    original = client._request

    def conflict(method, key, body=b"", **kwargs):
        if key.endswith("/ledger.json") and "If-Match" in (kwargs.get("extra_headers") or {}):
            raise PublishError("R2 PUT failed with HTTP 412.")
        return original(method, key, body, **kwargs)

    client._request = conflict
    with pytest.raises(LeaseConflict):
        publisher(client, candidate(tmp_path)).run(apply=True)
    assert client.put_keys == []


def test_quota_stop_has_zero_writes(tmp_path):
    client = MemoryR2()
    result = publisher(client, candidate(tmp_path), baseline=True, max_writes=0).run(apply=True)
    assert result["status"] == "quota_stop"
    assert client.put_keys == []
    assert result["class_b_reads"] > 0


def test_remote_object_work_is_bounded_and_concurrent(tmp_path):
    class SlowR2(MemoryR2):
        def __init__(self):
            super().__init__()
            self.active = 0
            self.maximum = 0
            self.guard = threading.Lock()

        def _request(self, method, key, body=b"", **kwargs):
            with self.guard:
                self.active += 1
                self.maximum = max(self.maximum, self.active)
            try:
                time.sleep(0.006)
                return super()._request(method, key, body, **kwargs)
            finally:
                with self.guard:
                    self.active -= 1

    root = tmp_path / "many"
    root.mkdir()
    objects = {}
    for index in range(24):
        body = f"body-{index}".encode()
        name = f"{index:02}.json"
        (root / name).write_bytes(body)
        objects[name] = ObjectInfo(hashlib.sha256(body).hexdigest(), len(body))
    client = SlowR2()
    pub = ShadowPublisher(
        client,
        "trial-1234-rev-abc",
        [Scope("sample-country", root, _manifest("sample-country", objects))],
        run_id="1234",
        run_attempt=1,
        revision_id="rev-abc",
        input_digest="a" * 64,
        workers=4,
    )
    started = time.monotonic()
    result = pub.run(apply=True)
    elapsed = time.monotonic() - started
    assert result["status"] == "verified"
    assert 1 < client.maximum <= 4
    # Sequential HEAD/GET/PUT/GET per object exceeds 0.5s at this latency.
    assert elapsed < 0.5
    assert result["puts"]["objects"] == 24


def test_parallel_uses_indices_for_unhashable_items(tmp_path):
    pub = publisher(MemoryR2(), candidate(tmp_path))
    rows = [("a", bytearray(b"one")), ("b", bytearray(b"two"))]
    assert list(pub._parallel(rows, lambda row: row[0], "index check")) == [
        (rows[0], "a"),
        (rows[1], "b"),
    ]


def test_phase_clock_resets_and_report_omits_touched_keys(tmp_path):
    pub = publisher(MemoryR2(), candidate(tmp_path))
    list(pub._parallel([1], lambda value: value, "phase one"))
    first_start = pub._phase_started
    list(pub._parallel([1], lambda value: value, "phase two"))
    assert pub._phase_started >= first_start
    report = pub._report("planned")
    assert "touched" not in report


def test_upload_checkpoints_are_interleaved_and_sorted(tmp_path, monkeypatch):
    import atlas.publish.shadow as shadow_module

    monkeypatch.setattr(shadow_module, "LEDGER_BATCH_SIZE", 2)

    class LoggedR2(MemoryR2):
        def __init__(self):
            super().__init__()
            self.request_log = []
            self.object_puts = 0

        def _request(self, method, key, body=b"", **kwargs):
            self.request_log.append((method, key, body))
            result = super()._request(method, key, body, **kwargs)
            if method == "PUT" and "/objects/" in key:
                self.object_puts += 1
                if self.object_puts == 4:
                    raise OSError("simulated interruption after four objects")
            return result

    root = tmp_path / "checkpoint"
    root.mkdir()
    objects = {}
    for index in range(8):
        body = f"body-{index}".encode()
        name = f"{index:02}.json"
        (root / name).write_bytes(body)
        objects[name] = ObjectInfo(hashlib.sha256(body).hexdigest(), len(body))
    client = LoggedR2()
    pub = ShadowPublisher(
        client,
        "trial-1234-rev-abc",
        [Scope("sample-country", root, _manifest("sample-country", objects))],
        run_id="1234",
        run_attempt=1,
        revision_id="rev-abc",
        input_digest="a" * 64,
        workers=2,
    )
    with pytest.raises(OSError, match="after four objects"):
        pub.run(apply=True)
    object_put_positions = [
        i
        for i, (method, key, _) in enumerate(client.request_log)
        if method == "PUT" and "/objects/" in key
    ]
    ledger_puts = [
        (i, body)
        for i, (method, key, body) in enumerate(client.request_log)
        if method == "PUT" and key.endswith("/ledger.json")
    ]
    # A time or batch checkpoint must land before the upload phase finishes.
    interleaved = [
        body
        for pos, body in ledger_puts
        if object_put_positions[0] < pos < object_put_positions[-1]
    ]
    assert interleaved and any(json.loads(body)["runs"][0]["verified_keys"] for body in interleaved)
    ledger = json.loads(client.values["global-refresh/shadow/trial-1234-rev-abc/ledger.json"])
    keys = ledger["runs"][0]["verified_keys"]
    assert keys and keys == sorted(keys)
    # Each verified fresh object contributes exactly once, including drained workers.
    assert ledger["runs"][0]["put_attempts"]["class_a"] == len(keys)


def test_failed_checkpoint_drains_workers_before_failure_ledger(tmp_path, monkeypatch):
    import atlas.publish.shadow as shadow_module

    monkeypatch.setattr(shadow_module, "LEDGER_BATCH_SIZE", 1)

    class FailingCheckpoint(MemoryR2):
        def __init__(self):
            super().__init__()
            self.ledger_calls = 0

        def _request(self, method, key, body=b"", **kwargs):
            if method == "PUT" and key.endswith("/ledger.json"):
                self.ledger_calls += 1
                if self.ledger_calls == 2:
                    raise OSError("checkpoint failed")
            if method == "PUT" and "/objects/" in key:
                time.sleep(0.01)
            return super()._request(method, key, body, **kwargs)

    root = tmp_path / "checkpoint-failure"
    root.mkdir()
    objects = {}
    for index in range(4):
        body = f"body-{index}".encode()
        name = f"{index}.json"
        (root / name).write_bytes(body)
        objects[name] = ObjectInfo(hashlib.sha256(body).hexdigest(), len(body))
    scope = Scope("sample-country", root, _manifest("sample-country", objects))
    client = FailingCheckpoint()
    pub = ShadowPublisher(
        client,
        "trial-1234-rev-abc",
        [scope],
        run_id="1234",
        run_attempt=1,
        revision_id="rev-abc",
        input_digest="a" * 64,
        workers=2,
    )
    with pytest.raises(OSError, match="checkpoint failed"):
        pub.run(apply=True)
    ledger = json.loads(client.values["global-refresh/shadow/trial-1234-rev-abc/ledger.json"])
    run = ledger["runs"][0]
    assert run["status"] == "failed"
    assert len(run["verified_keys"]) == run["put_attempts"]["class_a"]
    assert len(run["verified_keys"]) >= 1
    assert not any("/manifests/" in key for key in client.put_keys)


def test_landed_conditional_object_and_manifest_puts_are_verified(tmp_path):
    class LandedThenDropped(MemoryR2):
        dropped = set()

        def _request(self, method, key, body=b"", **kwargs):
            try:
                result = super()._request(method, key, body, **kwargs)
            except PublishError:
                raise
            category = (
                "object" if "/objects/" in key else "manifest" if "/manifests/" in key else None
            )
            if method == "PUT" and category and category not in self.dropped:
                self.dropped.add(category)
                raise PublishError("R2 PUT failed with HTTP 412 after retry")
            return result

    result = publisher(LandedThenDropped(), candidate(tmp_path), baseline=True).run(apply=True)
    assert result["status"] == "verified"


def test_worker_defaults_preserve_live_serial_and_shadow_parallelism():
    assert _worker_count(None, shadow=False) == 1
    assert _worker_count(None, shadow=True) == 32
    assert _worker_count(7, shadow=False) == _worker_count(7, shadow=True) == 7


@pytest.mark.parametrize("value", ["../bad", "trial-x-name", "trial-2-", "live-1-name"])
def test_namespace_validation(value):
    with pytest.raises(PublishError, match="Invalid shadow namespace"):
        validate_namespace(value)
