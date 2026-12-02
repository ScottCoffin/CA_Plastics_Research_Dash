from __future__ import annotations

import io
import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from urllib.error import HTTPError

import pytest

from atlas.publish import r2
from atlas.publish.region_retire import (
    LEDGER_SCHEMA,
    RETENTION_EPOCH,
    RetirePlan,
    apply_retirement,
    parse_ledger,
    plan_retirement,
    prepare_retirement,
    serialise_ledger,
)
from scripts.publish_region_r2 import _check_max_deletes, _preflight_remote_retirement

NOW = datetime(2027, 1, 5, 12, tzinfo=UTC)
OLD = datetime(2026, 12, 4, 12, tzinfo=UTC)
LIVE = "views/current.json"
ORPHAN = "views/evidence_bundle/old/facets.bin"
POINTER = "views/evidence_core.json"
VALUES = ("account", "access-key", "secret-value", "bucket")


def _entry(since=OLD, modified=OLD):
    return {"since": _stamp(since), "last_modified": _stamp(modified)}


def _stamp(value):
    value = value.astimezone(UTC)
    spec = "microseconds" if value.microsecond else "seconds"
    return value.isoformat(timespec=spec).replace("+00:00", "Z")


def _xml_page(entries, *, truncated=False, token=None, key_count=None):
    contents = "".join(
        f"<Contents><Key>{key}</Key><LastModified>{modified}</LastModified></Contents>"
        for key, modified in entries
    )
    next_token = f"<NextContinuationToken>{token}</NextContinuationToken>" if token else ""
    count = len(entries) if key_count is None else key_count
    return (
        "<ListBucketResult xmlns='http://s3.amazonaws.com/doc/2006-03-01/'>"
        f"<KeyCount>{count}</KeyCount>{contents}"
        f"<IsTruncated>{str(truncated).lower()}</IsTruncated>{next_token}</ListBucketResult>"
    ).encode()


def test_fresh_orphan_is_recorded_and_not_deleted():
    plan = plan_retirement([(ORPHAN, OLD)], set(), set(), {}, NOW.date(), NOW, 30)
    assert plan == RetirePlan((), {ORPHAN: _entry(NOW, OLD)}, (ORPHAN,), True)


def test_old_orphan_is_deleted_after_exact_elapsed_retention():
    plan = plan_retirement([(ORPHAN, OLD)], set(), set(), {ORPHAN: _entry()}, NOW.date(), NOW, 30)
    assert plan.deletes == (ORPHAN,)
    assert plan.orphans == {}


def test_elapsed_time_not_calendar_date_controls_eligibility():
    since = NOW - timedelta(days=29, hours=23, minutes=59)
    plan = plan_retirement(
        [(ORPHAN, OLD)], set(), set(), {ORPHAN: _entry(since, OLD)}, NOW.date(), NOW, 30
    )
    assert plan.deletes == ()


def test_ledger_since_older_than_last_modified_does_not_shortcut_retention():
    modified = NOW - timedelta(days=29)
    since = NOW - timedelta(days=31)
    plan = plan_retirement(
        [(ORPHAN, modified)], set(), set(), {ORPHAN: _entry(since, modified)}, NOW.date(), NOW, 30
    )
    assert plan.deletes == ()
    assert plan.orphans[ORPHAN]["since"] == _stamp(NOW)


def test_rewritten_object_restarts_its_clock():
    rewritten = NOW - timedelta(days=31)
    prior = _entry(OLD - timedelta(days=5), OLD - timedelta(days=5))
    plan = plan_retirement(
        [(ORPHAN, rewritten)], set(), set(), {ORPHAN: prior}, NOW.date(), NOW, 30
    )
    assert not plan.deletes
    assert plan.orphans == {ORPHAN: _entry(NOW, rewritten)}
    assert plan.new == (ORPHAN,)


def test_pointer_orphan_resets_dependencies_and_only_deletes_pointer():
    pointer_old = OLD - timedelta(days=1)
    dependency = "views/evidence_bundle/old/facets.bin"
    ledger = {POINTER: _entry(pointer_old, pointer_old), dependency: _entry(OLD, OLD)}
    plan = plan_retirement(
        [(POINTER, pointer_old), (dependency, OLD)], set(), set(), ledger, NOW.date(), NOW, 30
    )
    assert plan.deletes == (POINTER,)
    assert plan.orphans[dependency] == _entry(NOW, OLD)


def test_only_exact_region_summary_path_is_a_retirement_pointer():
    summary = "views/authors_summary.json"
    dependency = "views/authors_page_0001.json"
    ledger = {summary: _entry(), dependency: _entry()}
    plan = plan_retirement(
        [(summary, OLD), (dependency, OLD)], set(), set(), ledger, NOW.date(), NOW, 30
    )
    assert plan.deletes == (summary,)
    assert dependency in plan.orphans


def test_restored_and_unlisted_keys_are_removed_from_ledger():
    plan = plan_retirement(
        [(ORPHAN, OLD)],
        {ORPHAN},
        {ORPHAN},
        {ORPHAN: _entry(), "views/gone.bin": _entry()},
        NOW.date(),
        NOW,
        30,
    )
    assert plan.orphans == {}
    assert plan.ledger_changed


def test_missing_live_manifest_key_stops_retirement():
    with pytest.raises(r2.PublishError, match="listing is incomplete"):
        plan_retirement([], set(), {LIVE}, {}, NOW.date(), NOW, 30)


def test_v2_ledger_rejects_duplicate_keys_but_planner_restarts_far_future_clock():
    duplicate = b'{"schema":"retire-ledger-v2","schema":"retire-ledger-v2","orphans":{}}'
    with pytest.raises(r2.PublishError, match="Invalid R2 retirement ledger"):
        parse_ledger(duplicate, now=NOW)
    future = _entry(NOW + timedelta(minutes=6), OLD)
    plan = plan_retirement([(ORPHAN, OLD)], set(), set(), {ORPHAN: future}, NOW.date(), NOW, 30)
    assert plan.orphans[ORPHAN] == _entry(NOW, OLD)
    assert not plan.deletes


def test_retention_epoch_and_since_before_last_modified_restart_clock():
    before_floor = RETENTION_EPOCH - timedelta(microseconds=1)
    plan = plan_retirement(
        [(ORPHAN, OLD)], set(), set(), {ORPHAN: _entry(before_floor, OLD)}, NOW.date(), NOW, 30
    )
    assert plan.orphans[ORPHAN] == _entry(NOW, OLD)


@pytest.mark.parametrize(
    "entry",
    [
        {"since": "2026-10-01", "last_modified": "2026-10-01T00:00:00Z"},
        {"since": "2026-10-01T00:00:00+00:00", "last_modified": "2026-10-01T00:00:00Z"},
        {"since": "2026-10-01T00:00:00Z", "last_modified": "nope"},
    ],
)
def test_ledger_rejects_non_utc_or_unparsable_timestamps(entry):
    raw = json.dumps({"schema": LEDGER_SCHEMA, "orphans": {ORPHAN: entry}}).encode()
    with pytest.raises(r2.PublishError, match="Invalid R2 retirement ledger"):
        parse_ledger(raw, now=NOW)


def test_ledger_round_trip_uses_v2_shape():
    expected = {ORPHAN: _entry()}
    body = serialise_ledger(expected)
    assert json.loads(body) == {"schema": LEDGER_SCHEMA, "orphans": expected}
    assert parse_ledger(body, now=NOW) == expected


def test_listing_timestamp_string_and_observation_microseconds_are_preserved():
    observed = NOW.replace(microsecond=654321)
    listed_string = "2026-12-04T12:00:00.123400Z"
    listed_time = datetime.fromisoformat(listed_string.replace("Z", "+00:00"))
    plan = plan_retirement(
        [(ORPHAN, listed_time, listed_string)],
        set(),
        set(),
        {},
        observed.date(),
        observed,
        30,
    )
    assert plan.orphans[ORPHAN] == {
        "since": "2027-01-05T12:00:00.654321Z",
        "last_modified": listed_string,
    }


def test_list_objects_v2_parses_namespace_and_pages(monkeypatch):
    responses = [
        _xml_page(
            [(f"regions/sample/{ORPHAN}", "2026-10-01T00:00:00Z")],
            truncated=True,
            token="next / token",
        ),
        _xml_page([(f"regions/sample/{LIVE}", "2026-11-30T00:00:00Z")]),
    ]
    requests = _transport(monkeypatch, responses)
    charged = []
    result = _client().list_keys("views/", lambda: charged.append(1))
    assert result == [
        (ORPHAN, datetime(2026, 10, 1, tzinfo=UTC)),
        (LIVE, datetime(2026, 11, 30, tzinfo=UTC)),
    ]
    assert len(charged) == 2
    assert [req.method for req in requests] == ["GET", "GET"]


@pytest.mark.parametrize(
    "responses",
    [
        [
            _xml_page([], truncated=True, token="again"),
            _xml_page([], truncated=True, token="again"),
        ],
        [_xml_page([], truncated=False, token="contradiction")],
        [_xml_page([], key_count=1)],
        [
            _xml_page(
                [(f"regions/sample/{LIVE}", "2026-10-01T00:00:00Z")], truncated=True, token="next"
            ),
            _xml_page([(f"regions/sample/{LIVE}", "2026-10-01T00:00:00Z")]),
        ],
        [_xml_page([], truncated=True)],
    ],
)
def test_listing_integrity_errors_stop_listing(monkeypatch, responses):
    _transport(monkeypatch, responses)
    with pytest.raises(r2.PublishError, match="(Invalid R2 ListObjectsV2|repeated|1,000-page)"):
        _client().list_keys("views/", lambda: None)


@pytest.mark.parametrize(
    "raw",
    [
        b"<ListBucketResult><KeyCount>0</KeyCount><IsTruncated>false</IsTruncated></ListBucketResult>",
        (
            b"<x:ListBucketResult xmlns:x='urn:wrong'><x:KeyCount>0</x:KeyCount>"
            b"<x:IsTruncated>false</x:IsTruncated></x:ListBucketResult>"
        ),
        (
            b"<ListBucketResult xmlns='http://s3.amazonaws.com/doc/2006-03-01/'>"
            b"<KeyCount>0</KeyCount><KeyCount>0</KeyCount><IsTruncated>false</IsTruncated>"
            b"</ListBucketResult>"
        ),
        (
            b"<ListBucketResult xmlns='http://s3.amazonaws.com/doc/2006-03-01/'>"
            b"<KeyCount>0</KeyCount><IsTruncated>false</IsTruncated>"
            b"<IsTruncated>false</IsTruncated></ListBucketResult>"
        ),
        (
            b"<ListBucketResult xmlns='http://s3.amazonaws.com/doc/2006-03-01/'>"
            b"<KeyCount>0</KeyCount><IsTruncated>false</IsTruncated>"
            b"<NextContinuationToken>a</NextContinuationToken>"
            b"<NextContinuationToken>b</NextContinuationToken></ListBucketResult>"
        ),
    ],
)
def test_listing_requires_exact_root_and_cardinality(monkeypatch, raw):
    _transport(monkeypatch, [raw])
    with pytest.raises(r2.PublishError, match="Invalid R2 ListObjectsV2"):
        _client().list_keys("views/", lambda: None)


def test_listing_stops_at_one_thousand_pages(monkeypatch):
    requests = _transport(
        monkeypatch,
        [_xml_page([], truncated=True, token=f"page-{page}") for page in range(1000)],
    )
    with pytest.raises(r2.PublishError, match="1,000-page limit"):
        _client().list_keys("views/", lambda: None)
    assert len(requests) == 1000


def test_publish_callback_runs_inside_one_lock_and_shares_budget(tmp_path, monkeypatch):
    state = {"held": False, "budget": None}

    @contextmanager
    def fake_lock(_counter):
        assert not state["held"]
        state["held"] = True
        try:
            yield
        finally:
            state["held"] = False

    monkeypatch.setattr(r2, "_publish_lock", fake_lock)
    target = r2.PublishTarget(tmp_path, r2.Manifest(b"{}", 0, 0, {}), lambda raw: None)

    def after_publish(budget):
        assert state["held"]
        state["budget"] = budget
        assert plan_retirement([], set(), set(), {}, NOW.date(), NOW, 30).deletes == ()

    plans = r2.publish_many([target], tmp_path / "counter.json", after_publish=after_publish)
    assert plans and state["budget"] is not None
    assert not state["held"]


def test_retirement_charges_list_delete_and_ledger_put(tmp_path, monkeypatch):
    responses = [
        _manifest({LIVE: b"{}"}),
        serialise_ledger({ORPHAN: _entry()}),
        _xml_page(
            [(f"regions/sample/{ORPHAN}", _stamp(OLD)), (f"regions/sample/{LIVE}", _stamp(OLD))]
        ),
        _manifest({LIVE: b"{}"}),
        b"",
        b"",
    ]
    requests = _transport(monkeypatch, responses)
    budget = r2.WriteBudget(tmp_path / "counter.json", 10, None, lambda: NOW)
    client = _client()
    plan = prepare_retirement(
        client, slug="sample", local_keys={LIVE}, today=NOW.date(), now=NOW, days=30, budget=budget
    )
    apply_retirement(client, plan, budget, clock=lambda: NOW)
    assert [req.method for req in requests] == ["GET", "GET", "GET", "GET", "DELETE", "PUT"]


def test_pointer_retirement_persists_ledger_before_delete(tmp_path, monkeypatch):
    manifest = _manifest({})
    responses = [
        manifest,
        serialise_ledger({POINTER: _entry()}),
        _xml_page([(f"regions/sample/{POINTER}", _stamp(OLD))]),
        b"",
        manifest,
        b"",
    ]
    requests = _transport(monkeypatch, responses)
    budget = r2.WriteBudget(tmp_path / "counter.json", 20, None, lambda: NOW)
    client = _client()
    plan = prepare_retirement(
        client, slug="sample", local_keys=set(), today=NOW.date(), now=NOW, days=30, budget=budget
    )
    apply_retirement(client, plan, budget, clock=lambda: NOW)
    assert [req.method for req in requests] == ["GET", "GET", "GET", "PUT", "GET", "DELETE"]


def test_pointer_ledger_put_failure_prevents_every_delete(tmp_path, monkeypatch):
    manifest = _manifest({})
    responses = [
        manifest,
        serialise_ledger({POINTER: _entry()}),
        _xml_page([(f"regions/sample/{POINTER}", _stamp(OLD))]),
        *([500] * 6),
    ]
    requests = _transport(monkeypatch, responses)
    budget = r2.WriteBudget(tmp_path / "counter.json", 20, None, lambda: NOW)
    client = _client()
    plan = prepare_retirement(
        client, slug="sample", local_keys=set(), today=NOW.date(), now=NOW, days=30, budget=budget
    )
    with pytest.raises(r2.PublishError):
        apply_retirement(client, plan, budget, clock=lambda: NOW)
    assert all(req.method != "DELETE" for req in requests)


def test_manifest_change_after_planning_stops_before_delete(tmp_path, monkeypatch):
    manifest = _manifest({})
    changed = _manifest({LIVE: b"different"})
    responses = [
        manifest,
        serialise_ledger({POINTER: _entry()}),
        _xml_page([(f"regions/sample/{POINTER}", _stamp(OLD))]),
        b"",
        changed,
    ]
    requests = _transport(monkeypatch, responses)
    budget = r2.WriteBudget(tmp_path / "counter.json", 20, None, lambda: NOW)
    client = _client()
    plan = prepare_retirement(
        client, slug="sample", local_keys=set(), today=NOW.date(), now=NOW, days=30, budget=budget
    )
    with pytest.raises(r2.PublishError, match="manifest changed during retirement"):
        apply_retirement(client, plan, budget, clock=lambda: NOW)
    assert all(req.method != "DELETE" for req in requests)


def test_aggregate_max_deletes_checks_all_region_plans():
    plans = [RetirePlan((ORPHAN,), {}, (), False), RetirePlan((LIVE,), {}, (), False)]
    with pytest.raises(r2.PublishError, match="all regions left untouched"):
        _check_max_deletes(plans, 1)
    assert _check_max_deletes(plans, 2) == 2


def test_remote_preflight_stop_includes_publish_delete_and_ledger_puts(tmp_path):
    counter = tmp_path / "counter.json"
    counter.write_text('{"2027-01":8}', encoding="utf-8")
    budget = r2.WriteBudget(counter, 10, None, lambda: NOW)
    retirement = RetirePlan((ORPHAN,), {LIVE: _entry()}, (), True)
    with pytest.raises(r2.PublishError, match="Remote preflight stop: plan cannot finish"):
        _preflight_remote_retirement(budget, 1, [retirement])


def _manifest(objects):
    if not objects:
        objects = {"index.json": b"{}"}
    return json.dumps(
        {
            "schema": "atlas-region-manifest-v1",
            "region": "sample",
            "objects": {
                key: {"sha256": sha256(body).hexdigest(), "bytes": len(body)}
                for key, body in objects.items()
            },
        }
    ).encode()


def _client():
    return r2.R2Client(
        r2.Credentials(*VALUES), "regions/sample/", clock=lambda: NOW, sleep=lambda _: None
    )


def _transport(monkeypatch, responses):
    calls = iter(responses)
    requests = []

    def open_request(request, *, timeout):
        requests.append(request)
        result = next(calls)
        if isinstance(result, BaseException):
            raise result
        if isinstance(result, int):
            raise HTTPError(request.full_url, result, "failure", {}, io.BytesIO(b"failure"))
        return io.BytesIO(result)

    monkeypatch.setattr(
        r2, "build_opener", lambda *_: type("Opener", (), {"open": staticmethod(open_request)})()
    )
    return requests


def test_stale_plan_is_refused_before_any_request(tmp_path, monkeypatch):
    # A run that stalls between listing and deleting must re-plan: its clocks are no longer true.
    from datetime import timedelta

    requests = _transport(monkeypatch, [])
    budget = r2.WriteBudget(tmp_path / "counter.json", 20, None, lambda: NOW)
    plan = RetirePlan((POINTER,), {}, (), True, live_manifest=b"{}", observed_at=NOW)
    later = NOW + timedelta(hours=25)
    with pytest.raises(r2.PublishError, match="stale"):
        apply_retirement(_client(), plan, budget, clock=lambda: later)
    assert requests == []


def test_summary_pointer_needs_a_name():
    from atlas.publish.region_retire import _is_region_pointer

    assert _is_region_pointer("views/authors_summary.json")
    assert not _is_region_pointer("views/_summary.json")
