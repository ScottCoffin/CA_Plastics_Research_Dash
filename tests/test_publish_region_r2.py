"""GP-SCALE-3 regional uploads on the shared GX-3 Class A budget."""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import pytest

from atlas.publish import r2, region_r2
from scripts import publish_region_r2

NOW = datetime(2026, 11, 29, tzinfo=UTC)


def make_export(folder: Path) -> None:
    for key in region_r2.REQUIRED_FILES | {"authors/A2.json", "institution_works/I1.json"}:
        path = folder / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(key.encode())


def make_target(folder, slug, prior, requests):
    client = r2.R2Client(r2.Credentials("account", "key", "secret", "bucket"), f"regions/{slug}/")

    def respond(req, *, timeout):
        assert timeout == 60
        requests.append(req)
        return io.BytesIO(prior.body if req.method == "GET" else b"")

    client._open = respond
    return r2.PublishTarget(
        folder,
        region_r2.build_manifest(folder, slug),
        partial(region_r2.parse_manifest, slug=slug),
        client,
    )


def test_region_changed_only_manifest_last_and_cache_headers(tmp_path):
    folder = tmp_path / "export"
    make_export(folder)
    slug = "sample-country"
    prior = region_r2.build_manifest(folder, slug)
    assert region_r2.parse_manifest(prior.body, slug) == prior
    (folder / "bundle/facets.bin").write_bytes(b"\x00\x01")
    (folder / "index.json").write_bytes(b"{}")
    requests = []
    target = make_target(folder, slug, prior, requests)
    counter = tmp_path / "r2_writes.json"
    counter.write_text('{"2026-11": 3}', encoding="utf-8")
    (plan,) = r2.publish_many([target], counter, apply=True, ceiling=6, clock=lambda: NOW)
    assert plan.shards == ("bundle/facets.bin", "index.json")
    assert plan.write_count == 3
    prefix = f"https://account.r2.cloudflarestorage.com/bucket/regions/{slug}/"
    assert [(req.method, req.full_url.removeprefix(prefix)) for req in requests] == [
        ("GET", "manifest.json"),
        ("PUT", "bundle/facets.bin"),
        ("PUT", "index.json"),
        ("PUT", "manifest.json"),
    ]
    assert [req.get_header("Cache-control") for req in requests[1:]] == [
        "public, max-age=3600",
        "public, max-age=300",
        "public, max-age=300",
    ]
    assert requests[1].get_header("Content-type") == "application/octet-stream"
    assert requests[2].get_header("Content-type") == "application/json"
    assert requests[0].get_header("User-agent") == "Plastiverse-Atlas-R2/1.0"
    assert requests[-1].data == target.manifest.body
    assert json.loads(counter.read_bytes()) == {"2026-11": 6}
    assert r2.plan_publish(target.manifest, target.manifest).write_count == 0


@pytest.mark.parametrize("limits", [{"ceiling": 7}, {"max_writes": 3}])
def test_region_batch_uses_aggregate_budget_before_any_put(tmp_path, limits):
    requests = []
    targets = []
    for slug in ("first", "second"):
        folder = tmp_path / slug
        make_export(folder)
        old = region_r2.build_manifest(folder, slug)
        (folder / "index.json").write_bytes(b"{}")
        targets.append(make_target(folder, slug, old, requests))
    counter = tmp_path / "r2_writes.json"
    counter.write_text('{"2026-11": 4}', encoding="utf-8")
    with pytest.raises(r2.PublishError, match="would be exceeded"):
        r2.publish_many(targets, counter, apply=True, clock=lambda: NOW, **limits)
    assert [req.method for req in requests] == ["GET", "GET"]
    assert json.loads(counter.read_bytes()) == {"2026-11": 4}


def test_region_manifest_rejects_unsafe_keys_and_missing_exports(tmp_path):
    make_export(tmp_path)
    raw = json.loads(region_r2.build_manifest(tmp_path, "first").body)
    with pytest.raises(r2.PublishError, match="Invalid R2 manifest"):
        region_r2.parse_manifest(json.dumps(raw).encode(), "second")
    raw["objects"]["bundle/../index.json"] = raw["objects"]["index.json"]
    with pytest.raises(r2.PublishError, match="Invalid R2 manifest"):
        region_r2.parse_manifest(json.dumps(raw).encode(), "first")
    (tmp_path / "bundle/facets.bin").unlink()
    with pytest.raises(r2.PublishError, match="Incomplete export.*bundle/facets.bin"):
        region_r2.build_manifest(tmp_path, "first")


def test_region_manifest_includes_scope_module_payloads(tmp_path):
    make_export(tmp_path)
    module = tmp_path / "modules" / "funding.json"
    module.parent.mkdir()
    module.write_text('{"module":"funding"}\n', encoding="utf-8")

    manifest = region_r2.build_manifest(tmp_path, "first")

    assert "modules/funding.json" in manifest.objects
    assert manifest.objects["modules/funding.json"].bytes == module.stat().st_size


def test_pilot_cli_requires_trial_and_defaults_to_offline(tmp_path, monkeypatch, capsys):
    def no_credentials(_):
        pytest.fail("Offline dry run must not read credentials")

    monkeypatch.setattr(publish_region_r2, "load_credentials", no_credentials)
    counter = tmp_path / "r2_writes.json"
    args = ["--region", "fiji", "--counter", str(counter)]
    assert publish_region_r2.main(args) == 1
    assert "fiji is hosted on Pages" in capsys.readouterr().err
    assert publish_region_r2.main([*args, "--trial"]) == 0
    output = capsys.readouterr().out
    assert "Offline dry run" in output
    assert "fiji:" in output
    assert not counter.exists()


def test_parallel_workers_put_every_shard_then_the_manifest_last(tmp_path):
    folder = tmp_path / "export"
    make_export(folder)
    slug = "sample-country"
    prior = region_r2.build_manifest(folder, slug)
    for key in ("bundle/facets.bin", "index.json", "authors/A2.json", "institution_works/I1.json"):
        (folder / key).write_bytes(b"changed " + key.encode())
    requests = []
    target = make_target(folder, slug, prior, requests)
    counter = tmp_path / "r2_writes.json"
    (plan,) = r2.publish_many([target], counter, apply=True, clock=lambda: NOW, workers=4)
    marker = f"regions/{slug}/"
    puts = [req.full_url.rsplit(marker, 1)[1] for req in requests if req.method == "PUT"]
    assert sorted(puts[:-1]) == sorted(plan.shards)
    assert puts[-1] == "manifest.json"
    assert json.loads(counter.read_bytes()) == {"2026-11": plan.write_count}
    with pytest.raises(ValueError):
        r2.publish_many([target], counter, apply=False, workers=0)


def test_atomic_write_retries_a_briefly_locked_target(tmp_path, monkeypatch):
    target = tmp_path / "r2_writes.json"
    target.write_text("{}", encoding="utf-8")
    real_replace = Path.replace
    calls = {"n": 0}

    def flaky_replace(self, other):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError("locked by a reader")
        return real_replace(self, other)

    monkeypatch.setattr(Path, "replace", flaky_replace)
    monkeypatch.setattr(r2.time, "sleep", lambda seconds: None)
    r2._atomic_write(target, b'{"2026-12": 1}')
    assert target.read_bytes() == b'{"2026-12": 1}'
    assert calls["n"] == 3


def test_cli_refuses_a_scope_over_the_payload_budget(tmp_path, monkeypatch, capsys):
    from atlas.build import scope_budget

    monkeypatch.setattr(scope_budget, "RAW_LIMIT", 1)
    counter = tmp_path / "r2_writes.json"
    args = ["--region", "fiji", "--trial", "--counter", str(counter)]
    assert publish_region_r2.main(args) == 1
    assert "Over the payload budget for fiji" in capsys.readouterr().err
    assert not counter.exists()
