"""Offline gates for the weekly release coordinator."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import urllib.error
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/global_release.py"
spec = importlib.util.spec_from_file_location("global_release", SCRIPT)
assert spec and spec.loader
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class MemoryR2:
    def __init__(self):
        self.data = {}
        self.attempts = 0
        self.race = False

    def head(self, key):
        return {"etag": str(self.attempts)} if key in self.data else None

    def get(self, key):
        return self.data.get(key)

    def _request(self, method, key, body, extra_headers):
        self.attempts += 1
        if self.race:
            self.race = False
            raise RuntimeError("R2 PUT failed with HTTP 412")
        self.data[key] = body


def test_ledger_seed_reservation_and_race():
    client = MemoryR2()
    release.ledger_seed(client, "2026-12", 526175)
    client.race = True
    row = release.ledger_reserve(client, "2026-12", "r1", 200)
    assert row["reservations"]["r1"]["actual"] is None
    assert client.attempts == 3
    release.ledger_reserve(client, "2026-12", "r1", 200)
    assert client.attempts == 3
    release.ledger_close(client, "2026-12", "r1", 185)
    assert json.loads(next(iter(client.data.values())))["total"] >= 526375


def test_ledger_unknown_and_limit_have_no_puts():
    client = MemoryR2()
    with pytest.raises(release.Stop) as error:
        release.ledger_reserve(client, "2026-12", "r1", 1)
    assert error.value.code == 3 and client.attempts == 0
    release.ledger_seed(client, "2026-12", 799999)
    before = client.attempts
    with pytest.raises(release.Stop) as error:
        release.ledger_reserve(client, "2026-12", "r1", 1)
    assert error.value.code == 3 and client.attempts == before


def test_invalid_ledger_is_unknown_without_put():
    client = MemoryR2()
    client.data["ledger/r2_writes/2026-12.json"] = (
        b'{"schema":"r2-writes.v1","month":"2026-12","total":"bad","reservations":{}}'
    )
    with pytest.raises(release.Stop) as error:
        release.ledger_reserve(client, "2026-12", "r1", 1)
    assert error.value.gate == "ledger_unknown" and client.attempts == 0


def test_plan_max_puts_stops_before_clients(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    folder = tmp_path / release.REFRESH
    folder.mkdir(parents=True)
    for name, value in {
        "affected.json": {"slugs": ["france"]},
        "revision.json": {"revision_id": "r1"},
        "changes.json": {},
        "caches.json": {"prefix": "caches/test"},
    }.items():
        (folder / name).write_text(json.dumps(value))
    monkeypatch.setattr(release, "selection", lambda *_: (["france"], [], []))
    monkeypatch.setattr(
        release,
        "publisher_plan",
        lambda *_: {
            "regions": {"france": {"changed_objects": ["one"], "manifest_put": True}},
            "totals": {"puts": 9, "bytes": 100},
        },
    )
    monkeypatch.setattr(
        release, "clients", lambda: pytest.fail("client opened before max PUT gate")
    )
    with pytest.raises(release.Stop) as error:
        release.make_plan([], 1)
    assert error.value.gate == "max_puts" and error.value.code == 3


def test_ingest_global_ownership_constant():
    workflow = (SCRIPT.parents[1] / ".github/workflows/ingest_works.yml").read_text()
    commit_step = workflow.split("git add -f \\", 1)[1].split("git diff --cached", 1)[0]
    owned = set(re.findall(r"site/data/global/([A-Za-z0-9_.-]+)", commit_step))
    # Both jobs derive these two from countries.json; see RELEASE_GLOBAL.
    assert owned - {"regions.json", "groups"} == release.INGEST_GLOBAL
    assert release.INGEST_GLOBAL.isdisjoint(release.RELEASE_GLOBAL)
    assert not (release.INGEST_GLOBAL & {"countries.json", "flow.json", "graphs", "scopes"})


def test_pages_allowlist_excludes_ingest_and_california(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setattr(release, "git", lambda *_: "")
    for name in (
        "site/data/france/index.json",
        "site/data/california/index.json",
        "site/data/global/countries.json",
        "site/data/global/explore.json",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}")
    paths = release.allowed_paths({"pages": ["france"]})
    assert "site/data/france/index.json" in paths
    assert "site/data/global/countries.json" in paths
    assert "site/data/global/explore.json" not in paths
    assert "site/data/california/index.json" not in paths


def test_file_size_gate_in_temp_git(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    subprocess.run(["git", "-C", tmp_path, "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", tmp_path, "config", "user.name", "Test"], check=True)
    (tmp_path / "README").write_text("base")
    subprocess.run(["git", "-C", tmp_path, "add", "README"], check=True)
    subprocess.run(["git", "-C", tmp_path, "commit", "-qm", "base"], check=True)
    target = tmp_path / "site/data/france/index.json"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"x" * 50_000_001)
    with pytest.raises(release.Stop) as error:
        release.pages_commit({"pages": ["france"], "only": [], "release_id": "r1"})
    assert error.value.code == 4 and error.value.gate == "file_size"
    assert (
        subprocess.check_output(["git", "-C", tmp_path, "rev-list", "--count", "HEAD"]).strip()
        == b"1"
    )


def test_pages_commit_rebases_moving_main_and_preserves_unrelated(tmp_path, monkeypatch):
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    rival = tmp_path / "rival"
    subprocess.run(["git", "init", "-q", "--bare", origin], check=True)
    subprocess.run(["git", "clone", "-q", origin, work], check=True)

    def g(repo, *args):
        return subprocess.run(
            ["git", "-C", repo, *args], check=True, text=True, capture_output=True
        ).stdout.strip()

    g(work, "checkout", "-qb", "main")
    g(work, "config", "user.email", "test@example.com")
    g(work, "config", "user.name", "Test")
    (work / "README").write_text("base")
    g(work, "add", "README")
    g(work, "commit", "-qm", "base")
    g(work, "push", "-u", "origin", "main")
    subprocess.run(["git", "clone", "-q", "-b", "main", origin, rival], check=True)
    g(rival, "config", "user.email", "test@example.com")
    g(rival, "config", "user.name", "Test")
    (rival / "daily.txt").write_text("daily")
    g(rival, "add", "daily.txt")
    g(rival, "commit", "-qm", "daily")
    g(rival, "push", "origin", "main")
    candidate = work / "site/data/france/index.json"
    candidate.parent.mkdir(parents=True)
    candidate.write_text('{"changed":true}')
    (work / "unrelated.txt").write_text("keep locally")
    monkeypatch.setattr(release, "ROOT", work)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    original = release.run
    monkeypatch.setattr(
        release,
        "run",
        lambda *args, **kwargs: (
            subprocess.CompletedProcess(args, 0, "100\n", "")
            if args[0] == "gh"
            else original(*args, **kwargs)
        ),
    )
    plan = release.pages_commit({"pages": ["france"], "only": [], "release_id": "r1"})
    assert plan["commit"] == g(origin, "rev-parse", "main")
    tree = g(origin, "ls-tree", "-r", "--name-only", "main")
    assert "site/data/france/index.json" in tree and "daily.txt" in tree
    assert (work / "unrelated.txt").read_text() == "keep locally"


@pytest.mark.parametrize("gate", ["repository_size", "packed_size"])
def test_pages_commit_remaining_size_gates(tmp_path, monkeypatch, gate):
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    subprocess.run(["git", "-C", tmp_path, "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", tmp_path, "config", "user.name", "Test"], check=True)
    (tmp_path / "README").write_text("base")
    subprocess.run(["git", "-C", tmp_path, "add", "README"], check=True)
    subprocess.run(["git", "-C", tmp_path, "commit", "-qm", "base"], check=True)
    target = tmp_path / "site/data/france/index.json"
    target.parent.mkdir(parents=True)
    target.write_text("{}")
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    original = subprocess.run

    def fake(*args, **kwargs):
        command = args[0]
        if tuple(command[:2]) == ("gh", "api"):
            return subprocess.CompletedProcess(
                command, 0, "900001\n" if gate == "repository_size" else "100\n", ""
            )
        if tuple(command[:2]) == ("git", "pack-objects"):
            body = b"x" * 25_000_000 if gate == "packed_size" else b"pack"
            return subprocess.CompletedProcess(command, 0, body, b"")
        return original(*args, **kwargs)

    monkeypatch.setattr(release.subprocess, "run", fake)
    with pytest.raises(release.Stop) as error:
        release.pages_commit({"pages": ["france"], "only": [], "release_id": "r1"})
    assert error.value.code == 4 and error.value.gate == gate
    assert (
        original(
            ["git", "-C", tmp_path, "rev-list", "--count", "HEAD"], check=True, capture_output=True
        ).stdout.strip()
        == b"1"
    )


def test_workflow_order_and_watchdog():
    weekly = (SCRIPT.parents[1] / ".github/workflows/global_release_weekly.yml").read_text()
    steps = [
        weekly.index(s)
        for s in (
            "global_dryrun.py",
            "region_release.py expire --older-than 14d --apply",
            "global_release.py plan",
            "global_release.py pages-commit",
            "global_release.py wait-deploy",
            "global_release.py promote",
        )
    ]
    assert steps == sorted(steps)
    assert "30 15 * * 3" in weekly and "ENABLE_GLOBAL_RELEASE" in weekly
    assert "author_metrics_upkeep.py cap --requested 2000" in weekly
    assert 'global_delta_fetch.py --max-credits "$cap"' in weekly
    assert 'plan --mode "$RELEASE_MODE"' in weekly
    assert "JOB_STARTED=$(date +%s)" in weekly
    assert "60000" not in weekly and "110000" in weekly
    assert "displayTitle" in weekly and "--event schedule" not in weekly
    assert "github.run_name" not in weekly and '-z "$ONLY_REGIONS" ]]' in weekly
    watchdog = (SCRIPT.parents[1] / ".github/workflows/watchdog.yml").read_text()
    assert "weekly_run_stale" in watchdog and "live_manifests" in watchdog
    assert "global_release.py watch" in watchdog
    assert "--event schedule" not in watchdog


def test_promote_backups_before_publish_and_marks_last(monkeypatch, tmp_path):
    events = []
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setattr(release, "clients", lambda: (object(), object()))

    def reserve(*_):
        events.append("reserve")
        return {"total": 20, "reservations": {"r1": {"charged": 20}}}

    monkeypatch.setattr(release, "ledger_reserve", reserve)
    monkeypatch.setattr(release, "ledger_close", lambda *_: events.append("close"))
    monkeypatch.setattr(release, "command", lambda *args: events.append(args[1]))
    monkeypatch.setattr(release, "verify_live", lambda *_: events.append("live_verify"))
    monkeypatch.setattr(release, "verify_manifests", lambda *_: events.append("manifests"))
    monkeypatch.setattr(release, "report", lambda *_: None)
    monkeypatch.setattr(release, "git", lambda *_: "a" * 40)
    plan = {
        "pages": [],
        "regions": ["france"],
        "aggregates": [],
        "only": [],
        "release_id": "r1",
        "revision": "r1",
        "caches": {"prefix": "c1"},
        "planned_puts": 20,
        "completed": [],
    }
    release.promote(plan)
    assert events.index("backup") < events.index("verify") < events.index("--apply")
    assert events.index("mark-released") > events.index("live_verify")
    assert events.count("live_verify") == 1 and events.count("manifests") == 1


def test_drill_restores_and_republishes(monkeypatch, tmp_path):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    events = []
    old = b'{"schema":"atlas-region-manifest-v1","region":"france","objects":{},"baseline":"empty"}'
    monkeypatch.setattr(release, "clients", lambda: (object(), object()))
    monkeypatch.setattr(
        release,
        "ledger_reserve",
        lambda *_: {"total": 100, "reservations": {"r1": {"charged": 50}}},
    )
    monkeypatch.setattr(release, "ledger_close", lambda *_: events.append("close"))
    monkeypatch.setattr(release, "command", lambda *args: events.append(args[1]))
    monkeypatch.setattr(release, "verify_live", lambda *_: events.append("verify_live"))
    monkeypatch.setattr(release, "verify_manifests", lambda *_: events.append("manifests"))
    monkeypatch.setattr(release, "get", lambda *_: old)
    monkeypatch.setattr(release, "report", lambda *_: None)
    monkeypatch.setattr(release, "git", lambda *_: "a" * 40)
    plan = {
        "pages": [],
        "regions": ["france"],
        "aggregates": [],
        "only": ["france"],
        "release_id": "r1",
        "revision": "r1",
        "caches": {"prefix": "caches/test"},
        "planned_puts": 50,
        "completed": [],
    }
    release.promote(plan, drill=True)
    assert events.count("--apply") == 1
    assert events.index("restore") > events.index("--apply")
    assert "mark-released" not in events
    assert events[-1] == "close" and plan["status"] == "drill_complete"


def test_completed_release_is_noop(monkeypatch):
    monkeypatch.setattr(release, "clients", lambda: pytest.fail("resume made a network call"))
    plan = {"completed": ["mark-released"]}
    assert release.promote(plan) is plan


def test_failed_pages_deployment_stops_before_r2(monkeypatch):
    sha = "a" * 40

    def fake_run(*args, **_):
        if args[:3] == ("gh", "run", "list"):
            return subprocess.CompletedProcess(
                args,
                0,
                json.dumps(
                    [
                        {
                            "headSha": sha,
                            "status": "completed",
                            "conclusion": "failure",
                        }
                    ]
                ),
                "",
            )
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(release, "run", fake_run)
    monkeypatch.setattr(release, "clients", lambda: pytest.fail("R2 opened"))
    with pytest.raises(release.Stop) as error:
        release.wait_deploy({"commit": sha})
    assert error.value.gate == "pages_deploy"


def test_only_without_drill_never_marks_released(monkeypatch, tmp_path):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    events = []
    old = b'{"schema":"atlas-region-manifest-v1","region":"france","objects":{},"baseline":"empty"}'
    monkeypatch.setattr(release, "clients", lambda: (object(), object()))
    monkeypatch.setattr(
        release, "ledger_reserve", lambda *_: {"total": 20, "reservations": {"r": {"charged": 20}}}
    )
    monkeypatch.setattr(release, "ledger_close", lambda *_: events.append("close"))
    monkeypatch.setattr(release, "command", lambda *args: events.append(args[1]))
    monkeypatch.setattr(release, "verify_live", lambda *_: None)
    monkeypatch.setattr(release, "verify_manifests", lambda *_: None)
    monkeypatch.setattr(release, "get", lambda *_: old)
    monkeypatch.setattr(release, "report", lambda *_: None)
    plan = {
        "pages": [],
        "regions": ["france"],
        "aggregates": [],
        "only": ["france"],
        "release_id": "r",
        "revision": "r",
        "caches": {"prefix": "caches/test"},
        "planned_puts": 20,
        "completed": [],
    }
    release.promote(plan)
    assert "mark-released" not in events
    assert "restore" in events and "close" in events
    assert plan["status"] == "drill_complete"


def test_porcelain_z_preserves_first_tracked_path_and_special_names(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    subprocess.run(["git", "-C", tmp_path, "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", tmp_path, "config", "user.name", "Test"], check=True)
    first = tmp_path / 'site/data/france/a "quote".json'
    first.parent.mkdir(parents=True)
    first.write_text("one")
    subprocess.run(["git", "-C", tmp_path, "add", "."], check=True)
    subprocess.run(["git", "-C", tmp_path, "commit", "-qm", "base"], check=True)
    first.write_text("two")
    other = tmp_path / "site/data/france/space name.json"
    other.write_text("new")
    paths, tracked = release.changed_paths()
    assert first.relative_to(tmp_path).as_posix() in tracked
    assert other.relative_to(tmp_path).as_posix() in paths


def test_full_mode_without_affected_and_month_rollover(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    folder = tmp_path / release.REFRESH
    folder.mkdir(parents=True)
    for name, value in {
        "revision.json": {"revision_id": "r1"},
        "changes.json": {"counts": {"added": 2, "updated": 3, "removed": 1}},
        "caches.json": {"prefix": "caches/test"},
    }.items():
        (folder / name).write_text(json.dumps(value))
    monkeypatch.setattr(
        release,
        "selection",
        lambda affected, only: (
            (["france"], [], []) if affected["full_rebuild"] else pytest.fail("not full")
        ),
    )
    monkeypatch.setattr(
        release, "publisher_plan", lambda *_: {"regions": {}, "totals": {"puts": 0, "bytes": 0}}
    )
    client = MemoryR2()
    client.data["ledger/r2_writes/2026-11.json"] = json.dumps(
        {"schema": "r2-writes.v1", "month": "2026-11", "total": 1, "reservations": {}}
    ).encode()
    monkeypatch.setattr(release, "clients", lambda: (client, client))
    monkeypatch.setattr(release, "storage_bytes", lambda *_: 0)

    class Clock:
        @staticmethod
        def now(*_):
            return __import__("datetime").datetime(2026, 12, 1, tzinfo=__import__("datetime").UTC)

    monkeypatch.setattr(release, "datetime", Clock)
    plan = release.make_plan([], 100, "full")
    assert plan["changes_count"] == 6
    assert json.loads(client.data["ledger/r2_writes/2026-12.json"])["opening"] == 0


def test_storage_projection_counts_a_replaced_object_once(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    folder = tmp_path / release.REFRESH
    folder.mkdir(parents=True)
    for name, value in {
        "affected.json": {"slugs": ["france"]},
        "revision.json": {"revision_id": "r1"},
        "changes.json": {},
        "caches.json": {"prefix": "caches/test"},
    }.items():
        (folder / name).write_text(json.dumps(value))
    old = {
        "schema": "r2-manifest.v1",
        "objects": {"kept.json": {"bytes": 1_000}, "changed.json": {"bytes": 400}},
    }
    raw = json.dumps(old).encode()

    class Info:
        def __init__(self, size):
            self.bytes = size

    class Manifest:
        objects = {key: Info(value["bytes"]) for key, value in old["objects"].items()}

    monkeypatch.setattr(release, "parse_manifest", lambda *_: Manifest)
    monkeypatch.setattr(release, "lost_files", lambda *_: [])
    monkeypatch.setattr(release, "selection", lambda *_: (["france"], [], []))
    row = {
        "changed_objects": ["changed.json", "new.json"],
        "manifest_put": True,
        "bytes": len(raw) + 900,
    }
    monkeypatch.setattr(
        release,
        "publisher_plan",
        lambda *_: {"regions": {"france": row}, "totals": {"puts": 3, "bytes": row["bytes"]}},
    )
    client = MemoryR2()
    month = release.datetime.now(release.UTC).strftime("%Y-%m")
    client.data[f"ledger/r2_writes/{month}.json"] = json.dumps(
        {"schema": "r2-writes.v1", "month": month, "total": 1, "reservations": {}}
    ).encode()
    client.data["regions/france/manifest.json"] = raw
    monkeypatch.setattr(release, "clients", lambda: (client, client))
    monkeypatch.setattr(release, "storage_bytes", lambda *_: 5_000)

    # Two buckets of 5,000 bytes. The old copies and the new files both exist afterwards.
    expected = 10_000 + row["bytes"]
    monkeypatch.setattr(release, "LIMIT", expected)
    plan = release.make_plan([], 100)
    assert plan["projected_storage_bytes"] == expected
    assert plan["backup_bytes"] == len(raw) + 400

    monkeypatch.setattr(release, "LIMIT", expected - 1)
    with pytest.raises(release.Stop) as error:
        release.make_plan([], 100)
    assert error.value.gate == "storage_limit" and error.value.code == 3


def test_http_retries_user_agent_and_watch(monkeypatch, tmp_path):
    calls = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self):
            return b"{}"

    def opener(req, timeout):
        calls.append((req.get_header("User-agent"), timeout))
        if len(calls) < 3:
            raise urllib.error.HTTPError(req.full_url, 503, "busy", {}, None)
        return Response()

    monkeypatch.setattr(release.urllib.request, "urlopen", opener)
    monkeypatch.setattr(release.time, "sleep", lambda *_: None)
    assert release.get("https://example.test") == b"{}"
    assert calls == [("atlas-release-check/1.0", 30)] * 3
    monkeypatch.setattr(release, "ROOT", tmp_path)
    registry = tmp_path / "site/data/global/regions.json"
    registry.parent.mkdir(parents=True)
    registry.write_text(
        json.dumps(
            {
                "regions": [
                    {"slug": f"r{i}", "kind": "country", "hostingTier": "r2"} for i in range(10)
                ]
            }
        )
    )
    monkeypatch.setattr(release, "get", lambda *_: b"bad")
    with pytest.raises(release.Stop, match="invalid live manifest"):
        release.watch()


def test_command_gate_and_report_shape(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setattr(
        release, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "failed")
    )
    with pytest.raises(release.Stop) as error:
        release.command("scripts/publish_region_r2.py", "--apply", "--region", "france")
    assert error.value.gate == "publish_region_r2:france"
    state = {"changes_count": 6, "interface_changes_needed": ["old"]}
    release.report(state)
    assert "interface_changes_needed" not in json.loads(
        (tmp_path / "global_release_report.json").read_text()
    )


def test_r2_tracked_data_is_allowed_and_builder_change_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    subprocess.run(["git", "-C", tmp_path, "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", tmp_path, "config", "user.name", "Test"], check=True)
    for name in (
        "site/data/france/region.json",
        "src/atlas/build/changed.py",
        "site/data/global/explore.json",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("base")
    subprocess.run(["git", "-C", tmp_path, "add", "."], check=True)
    subprocess.run(["git", "-C", tmp_path, "commit", "-qm", "base"], check=True)
    for name in (
        "site/data/france/region.json",
        "src/atlas/build/changed.py",
        "site/data/global/explore.json",
    ):
        (tmp_path / name).write_text("changed")
    plan = {"pages": [], "regions": ["france"], "only": [], "release_id": "r1"}
    assert "site/data/france/region.json" in release.allowed_paths(plan)
    with pytest.raises(release.Stop) as error:
        release.pages_commit(plan)
    assert error.value.gate == "allowlist"
    assert plan["uncommitted_changes"]["count"] == 2
    assert plan["uncommitted_changes"]["ingest_owned"] == ["site/data/global/explore.json"]
    assert plan["uncommitted_changes"]["other"] == ["src/atlas/build/changed.py"]


def test_pages_cancelled_run_waits_for_newer_success(monkeypatch, tmp_path):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    sha = "a" * 40
    target = tmp_path / "site/data/france/region.json"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"new")
    polls = []

    def fake_run(*args, **_):
        if args[:3] == ("gh", "run", "list"):
            polls.append(1)
            conclusion = "cancelled" if len(polls) == 1 else "success"
            return subprocess.CompletedProcess(
                args,
                0,
                json.dumps([{"headSha": sha, "status": "completed", "conclusion": conclusion}]),
                "",
            )
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(release, "run", fake_run)
    monkeypatch.setattr(release, "git", lambda *_: "")
    monkeypatch.setattr(release, "get", lambda *_: b"new")
    monkeypatch.setattr(release.time, "sleep", lambda *_: None)
    release.wait_deploy({"commit": sha, "committed_files": ["site/data/france/region.json"]})
    assert len(polls) == 2


def test_pages_dispatch_failure_is_named(monkeypatch):
    monkeypatch.setattr(
        release, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "dispatch rejected")
    )
    with pytest.raises(release.Stop) as error:
        release.wait_deploy({"commit": "a" * 40})
    assert error.value.gate == "pages_dispatch"


def test_pages_hash_retries_changed_data(monkeypatch, tmp_path):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    sha = "a" * 40
    target = tmp_path / "site/data/france/region.json"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"fresh")

    def fake_run(*args, **_):
        if args[:3] == ("gh", "run", "list"):
            return subprocess.CompletedProcess(
                args,
                0,
                json.dumps([{"headSha": sha, "status": "completed", "conclusion": "success"}]),
                "",
            )
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(release, "run", fake_run)
    monkeypatch.setattr(release, "git", lambda *_: "")
    seen = []

    def fake_get(url):
        seen.append(url)
        return b"stale" if len(seen) == 1 else b"fresh"

    monkeypatch.setattr(release, "get", fake_get)
    monkeypatch.setattr(release.time, "sleep", lambda *_: None)
    release.wait_deploy(
        {
            "commit": sha,
            "committed_files": ["site/france/index.html", "site/data/france/region.json"],
        }
    )
    assert len(seen) == 2 and all("/data/france/region.json" in url for url in seen)


def test_time_budget_stops_between_scopes_without_owner(monkeypatch, tmp_path):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setenv("JOB_STARTED", "1")
    monkeypatch.setattr(release, "clients", lambda: (object(), object()))
    monkeypatch.setattr(
        release, "ledger_reserve", lambda *_: {"total": 20, "reservations": {"r": {"charged": 20}}}
    )
    closed = []
    monkeypatch.setattr(release, "ledger_close", lambda *a: closed.append(a[-1]))
    commands = []
    monkeypatch.setattr(release, "command", lambda *a: commands.append(a[1]))
    monkeypatch.setattr(release, "report", lambda *_: None)
    plan = {
        "pages": [],
        "regions": ["france"],
        "aggregates": [],
        "only": [],
        "release_id": "r",
        "planned_puts": 20,
        "completed": [],
    }
    with pytest.raises(release.Stop) as error:
        release.promote(plan)
    assert error.value.gate == "time_budget" and plan["needs_owner"] is False
    assert "mark-released" not in commands and "--apply" not in commands
    assert closed == [0]


def test_lost_files_names_scope_files_that_were_not_rebuilt(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    folder = tmp_path / "site/data/united-states"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text("{}")
    live = ["index.json", "modules/funding.json", "network.json", "authors/A1.json", "views/x.json"]
    assert release.lost_files(live, "united-states") == [
        "united-states/modules/funding.json",
        "united-states/network.json",
    ]
