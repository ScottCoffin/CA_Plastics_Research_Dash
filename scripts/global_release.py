#!/usr/bin/env python3
"""Fail-closed weekly global release orchestration."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from defusedxml import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.publish.r2 import R2Client, load_credentials  # noqa: E402
from atlas.publish.region_r2 import (  # noqa: E402
    build_aggregate_manifest,
    build_aggregate_shared_manifest,
    build_manifest,
    parse_manifest,
)
from atlas.publish.region_release import validate_id  # noqa: E402
from atlas.regions.hosting import hosting_sizes, hosting_tier, measure_payload  # noqa: E402
from atlas.regions.registry import load_registry  # noqa: E402

REFRESH = Path("data/interim/global_refresh")
REPORT = Path("global_release_report.json")
INGEST_GLOBAL = frozenset(
    {
        "global_counts.json",
        "world_raster.json",
        "explore_sample.json",
        "explore.json",
        "evidence_cells.json",
        "denominators.json",
    }
)
# The daily ingest also writes regions.json and groups/, from countries.json. A release changes
# countries.json, so it must ship them together. A concurrent ingest stops the rebase, before R2.
RELEASE_GLOBAL = frozenset(
    {
        "countries.json",
        "regions.json",
        "groups",
        "scopes",
        "flow.json",
        "graphs",
        "ambassador_regions.json",
        "ambassador_eligibility.json",
    }
)
GENERATED = frozenset(
    {
        "framework/src/components/region_registry.js",
        "worker/src/regions.generated.ts",
        "src/atlas/regions/hosting_sizes.json",
        "site/assets/pv-profile.css",
        "site/assets/pv-tokens.css",
        # Built from countries.json, which the release replaces. The ingest owns the other files.
        "site/data/california/region.json",
    }
)
ISSUE = "Weekly country refresh needs attention"
LIVE = "https://data.plastiverse.live/regions"
PAGES = "https://plastiverse.live"
WORKERS = "32"
LIMIT = 9_500_000_000


class Stop(Exception):
    def __init__(self, gate: str, message: str, code: int = 1):
        super().__init__(message)
        self.gate, self.code = gate, code


def run(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=ROOT, text=True, capture_output=True, check=check)  # noqa: S603 - caller selects commands


def command(*args: str) -> None:
    result = run(sys.executable, *args, check=False)
    if result.returncode:
        scope = next(
            (
                args[i + 1]
                for i, item in enumerate(args[:-1])
                if item in {"--region", "--aggregate"}
            ),
            None,
        )
        action = args[1] if len(args) > 1 and not args[1].startswith("--") else scope or "run"
        raise Stop(
            f"{Path(args[0]).stem}:{action}",
            result.stderr[-1000:] or result.stdout[-1000:],
        )


def read(name: str) -> dict:
    value = json.loads((ROOT / REFRESH / name).read_text())
    if not isinstance(value, dict):
        raise Stop("inputs", f"{name} must be an object")
    return value


def report(data: dict, gate: str = "ok", error: str = "") -> None:
    data.update(
        schema="global-release.v1",
        failed_gate=None if gate in {"ok", "drill_complete"} else gate,
        error=error,
        updated_at=datetime.now(UTC).isoformat(),
    )
    data.pop("interface_changes_needed", None)
    (ROOT / REPORT).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    lines = [
        "# Global release",
        "",
        f"Status: {gate}",
        f"Release: {data.get('release_id', 'unknown')}",
        f"Planned PUTs: {data.get('planned_puts', 'unknown')}",
        f"Pages commit: {data.get('commit', 'none')}",
        f"Scopes: {', '.join(data.get('regions', []) + data.get('aggregates', []))}",
    ]
    if error:
        lines.append(f"Failure: {error}")
    if data.get("committed_files"):
        lines += [
            "",
            f"Committed files: {len(data['committed_files'])}",
            *[f"- {p}" for p in data["committed_files"][:10]],
        ]
    if data.get("uncommitted_changes"):
        lines += [f"Uncommitted changes: {data['uncommitted_changes']['count']}"]
    lines = lines[:20]
    (ROOT / "global_release_report.md").write_text("\n".join(lines) + "\n")


def save_plan(data: dict) -> None:
    target = ROOT / REFRESH / "global_release_plan.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def clients() -> tuple[R2Client, R2Client]:
    private = load_credentials(
        ROOT / ".env",
        env_keys=(
            "GLOBAL_R2_ACCOUNT_ID",
            "GLOBAL_R2_ACCESS_KEY_ID",
            "GLOBAL_R2_SECRET_ACCESS_KEY",
            "GLOBAL_R2_BUCKET",
        ),
    )
    public = load_credentials(ROOT / ".env")
    return R2Client(private, ""), R2Client(public, "")


def ledger_update(client: R2Client, month: str, mutation) -> dict:
    if not re.fullmatch(r"20\d\d-(?:0[1-9]|1[0-2])", month):
        raise Stop("ledger", "invalid UTC month")
    key = f"ledger/r2_writes/{month}.json"
    for _ in range(8):
        head = client.head(key)
        raw = client.get(key) if head else None
        old = json.loads(raw) if raw else None
        new = mutation(old)
        if new is None:
            return old
        body = (json.dumps(new, sort_keys=True, separators=(",", ":")) + "\n").encode()
        headers = {"If-Match": head["etag"]} if head else {"If-None-Match": "*"}
        try:
            client._request("PUT", key, body, extra_headers=headers)
            return new
        except Exception as exc:
            if "HTTP 412" not in str(exc):
                raise
    raise Stop("ledger_race", "conditional ledger update lost eight races")


def ledger_seed(client: R2Client, month: str, writes: int) -> dict:
    if writes < 0 or writes > 799_999:
        raise Stop("ledger", "invalid opening count")

    def seed(old):
        if old:
            if not valid_ledger(old, month):
                raise Stop("ledger_unknown", "existing ledger is malformed", 3)
            return None
        return {
            "schema": "r2-writes.v1",
            "month": month,
            "opening": writes,
            "total": writes + 1,
            "reservations": {},
        }

    return ledger_update(
        client,
        month,
        seed,
    )


def valid_ledger(value: object, month: str) -> bool:
    return (
        isinstance(value, dict)
        and value.get("schema") == "r2-writes.v1"
        and value.get("month") == month
        and type(value.get("total")) is int
        and value["total"] >= 0
        and isinstance(value.get("reservations"), dict)
    )


def ledger_reserve(client: R2Client, month: str, release_id: str, planned: int) -> dict:
    def mutate(old):
        if not valid_ledger(old, month):
            raise Stop("ledger_unknown", "monthly shared ledger has not been seeded", 3)
        if release_id in old["reservations"]:
            if old["reservations"][release_id]["planned"] != planned:
                raise Stop("ledger", "reservation plan changed")
            return None
        if old["total"] + planned + 2 > 800_000:
            raise Stop("ledger_limit", "monthly PUT budget exceeded", 3)
        new = json.loads(json.dumps(old))
        new["total"] += planned + 2
        new["reservations"][release_id] = {
            "planned": planned,
            "charged": planned + 2,
            "actual": None,
        }
        return new

    return ledger_update(client, month, mutate)


def ledger_close(client: R2Client, month: str, release_id: str, actual: int) -> None:
    def mutate(old):
        row = old["reservations"][release_id]
        if row["actual"] is not None:
            return None
        new = json.loads(json.dumps(old))
        new["reservations"][release_id]["actual"] = actual
        # Keep the full reservation charged after a crash or an under-run.
        if actual > row["planned"]:
            raise Stop("ledger_overrun", "actual attempts exceed reservation")
        return new

    ledger_update(client, month, mutate)


def storage_bytes(client: R2Client) -> int:
    total = 0
    token = None
    seen = set()
    namespace = "{http://s3.amazonaws.com/doc/2006-03-01/}"
    for _ in range(1000):
        query = {"list-type": "2"}
        if token:
            query["continuation-token"] = token
        raw = client._request("GET", "", query=query, bucket_listing=True)
        if not isinstance(raw, bytes):
            raise Stop("storage_unknown", "bucket listing failed", 3)
        root = ElementTree.fromstring(raw)
        if root.tag != namespace + "ListBucketResult":
            raise Stop("storage_unknown", "invalid bucket listing", 3)
        for item in root.findall(namespace + "Contents"):
            size = item.findtext(namespace + "Size")
            if size is None or not size.isdecimal():
                raise Stop("storage_unknown", "bucket listing omits size", 3)
            total += int(size)
        if root.findtext(namespace + "IsTruncated") == "false":
            return total
        token = root.findtext(namespace + "NextContinuationToken")
        if not token or token in seen:
            raise Stop("storage_unknown", "bucket listing pagination failed", 3)
        seen.add(token)
    raise Stop("storage_unknown", "bucket listing exceeded 1000 pages", 3)


def selection(affected: dict, only: list[str]) -> tuple[list[str], list[str], list[str]]:
    rows = load_registry(ROOT / "regions/_registry.yml").regions
    selected = set(affected.get("slugs", []))
    if affected.get("full_rebuild"):
        selected = {r.slug for r in rows if r.slug != "california"}
    if not isinstance(affected.get("slugs"), list) or not all(isinstance(x, str) for x in selected):
        raise Stop("inputs", "invalid affected slugs")
    sizes = hosting_sizes(ROOT)
    r2, pages = [], []
    for row in rows:
        if row.slug not in selected or row.slug == "california" or not row.site_data_dir:
            continue
        size = sizes.get(row.slug) or measure_payload(ROOT / row.site_data_dir)
        (pages if hosting_tier(row.slug, size) == "pages" else r2).append(row.slug)
    if only:
        if len(only) != len(set(only)) or set(only) - set(r2):
            raise Stop("only", "--only must name exact affected R2-tier slugs")
        return only, [], []
    from global_dryrun import affected_aggregate_scopes

    return r2, pages, affected_aggregate_scopes(affected)


def publisher_plan(regions: list[str], aggregates: list[str]) -> dict:
    args = [sys.executable, "scripts/publish_region_r2.py"]
    for slug in regions:
        args += ["--region", slug]
    for slug in aggregates:
        args += ["--aggregate", slug]
    if aggregates:
        args += ["--aggregate-root", str(REFRESH / "aggregate")]
    args += ["--remote", "--report-json", str(REFRESH / "live_publish_plan.json")]
    result = run(*args, check=False)
    if result.returncode:
        raise Stop("publish_plan", result.stderr[-1000:] or result.stdout[-1000:])
    return read("live_publish_plan.json")


def lost_files(live_keys, slug: str) -> list[str]:
    """Live scope files that this checkout did not build.

    Shards of works and authors come and go. A scope's own files and modules do not, so a missing
    one means that its builder did not run here.
    """
    return sorted(
        f"{slug}/{key}"
        for key in live_keys
        if ("/" not in key or key.startswith("modules/"))
        and not (ROOT / "site/data" / slug / key).is_file()
    )


def make_plan(only: list[str], max_puts: int, mode: str = "delta") -> dict:
    if mode not in {"delta", "replay", "full"}:
        raise Stop("inputs", "invalid release mode")
    affected = {"slugs": [], "full_rebuild": True} if mode == "full" else read("affected.json")
    revision, changes, caches = (read(n) for n in ("revision.json", "changes.json", "caches.json"))
    revision_id = revision.get("revision_id") or revision.get("id")
    if not isinstance(revision_id, str):
        raise Stop("inputs", "revision ID missing")
    cache_prefix = caches.get("prefix") or caches.get("snapshot_prefix")
    if not isinstance(cache_prefix, str) or not cache_prefix.startswith("caches/"):
        raise Stop("inputs", "cache snapshot prefix missing")
    run_id = os.environ.get("GITHUB_RUN_ID", "local")
    release_id = validate_id(f"{revision_id}-{run_id}"[:64])
    regions, pages, aggregates = selection(affected, only)
    if not regions and not aggregates and not pages:
        raise Stop("selection", "no affected release scopes")
    published = (
        publisher_plan(regions, aggregates)
        if regions or aggregates
        else {"regions": {}, "totals": {"puts": 0, "bytes": 0}}
    )
    backup = 0
    for row in published["regions"].values():
        backup += len(row.get("changed_objects", [])) + int(bool(row.get("manifest_put")))
    multiplier = 2 if only else 1
    planned = multiplier * (published["totals"]["puts"] + backup) + 6
    print(
        f"Release plan: {len(regions)} R2 regions, {len(pages)} Pages regions, "
        f"{len(aggregates)} aggregates; {published['totals']['puts']} publication PUTs "
        f"({published['totals'].get('bytes', 0)} bytes), {backup} backup PUTs, {planned} in total"
    )
    plan = {
        "release_id": release_id,
        "revision": revision_id,
        "regions": regions,
        "pages": pages,
        "aggregates": aggregates,
        "only": only,
        "planned_puts": planned,
        "publish": published,
        "changes_count": sum(
            changes.get("counts", {}).get(k, 0) for k in ("added", "updated", "removed")
        ),
        "caches": {"prefix": cache_prefix},
        "commit": None,
        "completed": [],
    }
    if planned > max_puts or max_puts < 0:
        raise Stop("max_puts", f"{planned} projected PUTs exceeds {max_puts}", 3)
    private, public = clients()
    month = datetime.now(UTC).strftime("%Y-%m")
    key = f"ledger/r2_writes/{month}.json"
    raw = private.get(key)
    if not raw:
        year, number = map(int, month.split("-"))
        previous = f"{year - 1}-12" if number == 1 else f"{year}-{number - 1:02d}"
        prior_raw = private.get(f"ledger/r2_writes/{previous}.json")
        if not prior_raw or not valid_ledger(json.loads(prior_raw), previous):
            raise Stop("ledger_unknown", "monthly shared ledger has not been seeded", 3)
        ledger_seed(private, month, 0)
        raw = private.get(key)
    ledger = json.loads(raw)
    if not valid_ledger(ledger, month):
        raise Stop("ledger_unknown", "invalid monthly ledger", 3)
    if ledger["total"] + planned > 800_000:
        raise Stop("ledger_limit", "monthly PUT budget exceeded", 3)
    backup_bytes = 0
    growth = 0
    lost: list[str] = []
    for slug, row in published["regions"].items():
        old = public.get(f"regions/{slug}/manifest.json")
        replaced = 0
        if old:
            manifest = parse_manifest(old, slug)
            if slug in regions:
                lost += lost_files(manifest.objects, slug)
            replaced = len(old) + sum(
                manifest.objects[key].bytes
                for key in row.get("changed_objects", [])
                if key in manifest.objects
            )
            backup_bytes += replaced
        growth += max(0, row["bytes"] - replaced)
    if lost:
        raise Stop("lost_files", "files would vanish from the live site: " + ", ".join(lost[:10]))
    current = storage_bytes(private) + storage_bytes(public)
    # The release overwrites fixed keys, so a replaced object leaves only its backup copy behind.
    projected = current + backup_bytes + growth
    print(f"Storage: {current} bytes now, {backup_bytes} backup, {growth} growth, {projected} peak")
    if projected > LIMIT:
        raise Stop("storage_limit", f"projected storage {projected} bytes exceeds 9.5 GB", 3)
    plan["storage_bytes"] = current
    plan["backup_bytes"] = backup_bytes
    plan["projected_storage_bytes"] = projected
    save_plan(plan)
    return plan


def allowed_paths(plan: dict) -> set[str]:
    allowed = set(GENERATED)
    allowed.update(
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "site").glob("*/expert.html")
        if p.parent.name != "california" and p.is_file()
    )
    for slug in plan["pages"]:
        prefix = ROOT / "site/data" / slug
        if prefix.is_symlink() or not prefix.is_dir():
            raise Stop("allowlist", f"missing Pages region {slug}")
        allowed.update(p.relative_to(ROOT).as_posix() for p in prefix.rglob("*") if p.is_file())
        allowed.update(git("ls-files", "--", f"site/data/{slug}").splitlines())
    for slug in plan.get("regions", []):
        allowed.update(git("ls-files", "--", f"site/data/{slug}").splitlines())
    global_dir = ROOT / "site/data/global"
    for p in global_dir.rglob("*"):
        if p.is_file() and p.relative_to(global_dir).parts[0] in RELEASE_GLOBAL:
            allowed.add(p.relative_to(ROOT).as_posix())
    allowed.update(
        path
        for path in git("ls-files", "--", "site/data/global").splitlines()
        if Path(path).relative_to("site/data/global").parts[0] in RELEASE_GLOBAL
    )
    for p in (ROOT / "site/assets/region-data").rglob("*"):
        if p.is_file():
            allowed.add(p.relative_to(ROOT).as_posix())
    return allowed


def git(*args: str, check: bool = True) -> str:
    return run("git", *args, check=check).stdout


def changed_paths() -> tuple[set[str], set[str]]:
    output = git("status", "--porcelain", "-z", "--untracked-files=all")
    fields = output.split("\0")
    paths, tracked = set(), set()
    index = 0
    while index < len(fields) and fields[index]:
        item = fields[index]
        if len(item) < 4 or item[2] != " ":
            raise Stop("git_status", "invalid porcelain status")
        path = item[3:]
        paths.add(path)
        if item[:2] != "??":
            tracked.add(path)
        index += 2 if "R" in item[:2] or "C" in item[:2] else 1
    return paths, tracked


def pages_commit(plan: dict) -> dict:
    if plan["only"]:
        return plan
    allowed = allowed_paths(plan)
    paths, tracked = changed_paths()
    other = sorted(
        p
        for p in tracked - allowed
        if not (
            p.startswith("site/data/global/")
            and p.removeprefix("site/data/global/").split("/")[0] in INGEST_GLOBAL
        )
    )
    ingest = sorted(tracked - allowed - set(other))
    plan["uncommitted_changes"] = {
        "count": len(tracked - allowed),
        "ingest_owned": ingest[:50],
        "other": other[: max(0, 50 - len(ingest[:50]))],
    }
    if any(p.startswith(("framework/", "src/", "worker/")) for p in other):
        raise Stop(
            "allowlist",
            "tracked builder changes outside release allowlist: " + ", ".join(other[:5]),
        )
    staged = sorted(p for p in paths if p in allowed and (ROOT / p).is_file())
    removed = sorted(p for p in paths if p in allowed and not (ROOT / p).exists())
    if not staged and not removed:
        plan["commit"] = git("rev-parse", "HEAD").strip()
        plan["pages_skipped"] = True
        plan["deployed"] = True
        return plan
    for p in staged:
        if (ROOT / p).stat().st_size > 50_000_000:
            raise Stop("file_size", p, 4)
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise Stop("repository_size", "GITHUB_REPOSITORY missing", 4)
    size = run("gh", "api", f"repos/{repo}", "--jq", ".size", check=False)
    if size.returncode or not size.stdout.strip().isdigit():
        raise Stop("repository_size", "repository size unknown or exceeds 900 MB", 4)
    scratch = ROOT / "scratch"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="global-pages-", dir=scratch) as holder:
        worktree = Path(holder) / "checkout"
        git("worktree", "add", "--detach", str(worktree), "HEAD")
        try:

            def workgit(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
                return subprocess.run(  # noqa: S603 - git subcommands are selected here
                    ["git", *args],  # noqa: S607 - git is supplied by the runner
                    cwd=worktree,
                    text=True,
                    capture_output=True,
                    check=check,  # noqa: S607 - git is supplied by the runner
                )

            for name in staged:
                target = worktree / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / name, target)
            for name in removed:
                (worktree / name).unlink(missing_ok=True)
            if staged:
                workgit("add", "-f", "--", *staged)
            if removed:
                workgit("add", "-u", "--", *removed)
            names = workgit("diff", "--cached", "--name-only").stdout.splitlines()
            if set(names) - allowed:
                raise Stop("allowlist", "staged path outside release allowlist")
            if not names:
                plan["commit"] = git("rev-parse", "HEAD").strip()
                plan["pages_skipped"] = True
                plan["deployed"] = True
                return plan
            hashes = [
                workgit("rev-parse", f":{name}").stdout.strip()
                for name in names
                if (worktree / name).is_file()
            ]
            packed = subprocess.run(
                ["git", "pack-objects", "--stdout"],  # noqa: S607 - git is supplied by the runner
                cwd=worktree,
                input=("\n".join(hashes) + "\n").encode(),
                capture_output=True,
                check=False,
            )
            if packed.returncode or len(packed.stdout) + 1_000_000 > 25_000_000:
                raise Stop("packed_size", "packed commit exceeds 25 MB or cannot be measured", 4)
            if int(size.stdout) * 1024 + len(packed.stdout) > 900_000_000:
                raise Stop("repository_size", "projected repository exceeds 900 MB", 4)
            workgit(
                "-c",
                "user.name=github-actions[bot]",
                "-c",
                "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                "commit",
                "-m",
                f"Global country refresh {plan['release_id']}",
            )
            for _ in range(3):
                workgit("fetch", "origin", "main")
                base = workgit("rev-parse", "origin/main").stdout.strip()
                ancestor = workgit("merge-base", "HEAD", "origin/main").stdout.strip()
                if ancestor != base:
                    if workgit("rebase", "origin/main", check=False).returncode:
                        workgit("rebase", "--abort", check=False)
                        raise Stop("rebase_conflict", "main moved with a conflicting change")
                if workgit("push", "origin", "HEAD:main", check=False).returncode == 0:
                    break
            else:
                raise Stop("moving_main", "push rejected after three rebase attempts")
            plan["commit"] = workgit("rev-parse", "HEAD").stdout.strip()
            plan["committed_files"] = names
        finally:
            git("worktree", "remove", "--force", str(worktree))
    return plan


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "atlas-release-check/1.0"})  # noqa: S310 - release checks use fixed HTTPS hosts
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - callers use the fixed HTTPS hosts
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code != 429 and exc.code < 500:
                raise
            if attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt == 2:
                raise
        time.sleep(2**attempt)
    raise Stop("http", "request retries exhausted")


def wait_deploy(plan: dict) -> None:
    if plan.get("pages_skipped"):
        return
    sha = plan.get("commit")
    if not sha or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Stop("pages_commit", "commit SHA missing")
    dispatch = run("gh", "workflow", "run", "build_deploy.yml", "--ref", "main", check=False)
    if dispatch.returncode:
        raise Stop("pages_dispatch", dispatch.stderr[-1000:] or "Pages dispatch failed")
    deadline = time.monotonic() + 1800
    hash_deadline = None
    while time.monotonic() < deadline:
        git("fetch", "origin", "main")
        rows = json.loads(
            run(
                "gh",
                "run",
                "list",
                "--workflow",
                "build_deploy.yml",
                "--limit",
                "20",
                "--json",
                "headSha,status,conclusion,databaseId",
            ).stdout
        )
        for row in rows:
            head = row["headSha"]
            if (
                head != sha
                and run("git", "merge-base", "--is-ancestor", sha, head, check=False).returncode
            ):
                continue
            if row["status"] == "completed" and row["conclusion"] == "cancelled":
                continue
            if row["status"] == "completed" and row["conclusion"] != "success":
                raise Stop("pages_deploy", "deployment failed")
            if row["conclusion"] == "success":
                samples = [
                    p
                    for p in plan.get("committed_files", [])
                    if p.startswith("site/data/") and (ROOT / p).is_file()
                ][:3]
                if not samples:
                    samples = [
                        p
                        for p in plan.get("committed_files", [])
                        if p.startswith("site/") and (ROOT / p).is_file()
                    ][:3]
                if plan.get("committed_files") and not samples:
                    raise Stop("pages_hash", "no changed site file can be verified")
                if hash_deadline is None:
                    hash_deadline = time.monotonic() + 720
                    deadline = max(deadline, hash_deadline)
                try:
                    matches = all(
                        hashlib.sha256(
                            get(PAGES + "/" + p.removeprefix("site/") + f"?release={sha}")
                        ).digest()
                        == hashlib.sha256((ROOT / p).read_bytes()).digest()
                        for p in samples
                    )
                except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError):
                    matches = False
                if matches:
                    return
                if time.monotonic() >= hash_deadline:
                    raise Stop(
                        "pages_hash", "live files differ after 12 minutes: " + ", ".join(samples)
                    )
        time.sleep(20)
    raise Stop("pages_deploy", "deployment wait exceeded 30 minutes")


def verify_live(slugs: list[str], plan: dict) -> None:
    for slug in slugs:
        local = ROOT / (
            REFRESH / "aggregate" / ("shared" if slug == "_shared" else slug)
            if slug in plan["aggregates"] or slug == "_shared"
            else Path("site/data") / slug
        )
        raw = get(f"{LIVE}/{slug}/manifest.json?release={plan['release_id']}")
        manifest = parse_manifest(raw, slug)
        if slug == "_shared":
            expected = build_aggregate_shared_manifest(local)
        elif slug in plan["aggregates"]:
            expected = build_aggregate_manifest(local, slug)
        else:
            expected = build_manifest(local, slug)
        if manifest.objects != expected.objects:
            raise Stop("live_manifest", f"manifest differs for {slug}")
        for key in sorted(manifest.objects)[:3]:
            body = get(f"{LIVE}/{slug}/{key}?release={plan['release_id']}")
            if hashlib.sha256(body).hexdigest() != manifest.objects[key].sha256:
                raise Stop("live_object", f"object differs for {slug}/{key}")


def verify_manifests(slugs: list[str], plan: dict) -> None:
    for slug in slugs:
        local = ROOT / (
            REFRESH / "aggregate" / ("shared" if slug == "_shared" else slug)
            if slug in plan["aggregates"] or slug == "_shared"
            else Path("site/data") / slug
        )
        manifest = parse_manifest(
            get(f"{LIVE}/{slug}/manifest.json?release={plan['release_id']}"), slug
        )
        expected = (
            build_aggregate_shared_manifest(local)
            if slug == "_shared"
            else build_aggregate_manifest(local, slug)
            if slug in plan["aggregates"]
            else build_manifest(local, slug)
        )
        if manifest.objects != expected.objects:
            raise Stop("live_manifest", f"manifest differs for {slug}")


def watch() -> None:
    registry = json.loads((ROOT / "site/data/global/regions.json").read_text())
    slugs = [
        row["slug"]
        for row in registry["regions"]
        if row.get("kind") == "country" and row.get("hostingTier") == "r2"
    ]
    if len(slugs) < 10:
        raise Stop("live_manifests", "fewer than ten R2 countries")
    for slug in random.SystemRandom().sample(slugs, 10):
        url = f"{LIVE}/{slug}/manifest.json?watchdog={random.getrandbits(64)}"
        try:
            parse_manifest(get(url), slug)
        except Exception as exc:
            raise Stop("live_manifests", f"invalid live manifest for {slug}: {exc}") from exc


def promote(plan: dict, drill: bool = False) -> dict:
    drill = drill or bool(plan.get("only"))
    if "mark-released" in plan.get("completed", []):
        return plan
    if plan["pages"] and not plan.get("deployed"):
        raise Stop("pages_deploy", "Pages deployment has not been verified")
    private, _ = clients()
    month = datetime.now(UTC).strftime("%Y-%m")
    ledger = ledger_reserve(private, month, plan["release_id"], plan["planned_puts"])
    counter = ROOT / "data/interim/r2_writes.json"
    baseline = ledger["total"] - ledger["reservations"][plan["release_id"]]["charged"]
    if counter.is_file():
        counts = json.loads(counter.read_text())
        if counts.get(month, 0) < baseline:
            counts[month] = baseline
    else:
        counts = {month: baseline}
    counter.parent.mkdir(parents=True, exist_ok=True)
    counter.write_text(json.dumps(counts) + "\n")
    scopes = plan["regions"] + (["_shared"] + plan["aggregates"] if plan["aggregates"] else [])
    backup = [
        "scripts/region_release.py",
        "backup",
        "--release-id",
        plan["release_id"],
        "--aggregate-root",
        str(REFRESH / "aggregate"),
        "--apply",
        "--workers",
        WORKERS,
    ]
    for slug in plan["regions"]:
        backup += ["--region", slug]
    for slug in plan["aggregates"]:
        backup += ["--aggregate", slug]
    if "backup" not in plan["completed"]:
        command(*backup)
        command(
            "scripts/region_release.py",
            "verify",
            "--release-id",
            plan["release_id"],
            "--workers",
            WORKERS,
        )
        plan["completed"].append("backup")
        save_plan(plan)
        report(plan)
    writing = False
    try:
        originals = (
            {
                slug: get(f"{LIVE}/{slug}/manifest.json?before={plan['release_id']}")
                for slug in scopes
            }
            if drill or plan["only"]
            else {}
        )
        for slug in plan["regions"] + plan["aggregates"]:
            if slug in plan["completed"]:
                continue
            started = os.environ.get("JOB_STARTED")
            if started and time.time() - float(started) >= 270 * 60:
                plan["needs_owner"] = False
                save_plan(plan)
                raise Stop("time_budget", "job reached 270-minute publish budget")
            args = ["scripts/publish_region_r2.py", "--apply", "--workers", WORKERS]
            if slug in plan["aggregates"]:
                args += [
                    "--aggregate",
                    slug,
                    "--aggregate-root",
                    str(REFRESH / "aggregate"),
                    "--allow-aggregate-apply",
                ]
            else:
                args += ["--region", slug]
            writing = True
            command(*args)
            verify_live([slug], plan)
            plan["completed"].append(slug)
            save_plan(plan)
            report(plan)
        verify_manifests(scopes, plan)
        if drill:
            command(
                "scripts/region_release.py",
                "restore",
                "--release-id",
                plan["release_id"],
                "--apply",
            )
            command("scripts/region_release.py", "verify", "--release-id", plan["release_id"])
            for slug, old in originals.items():
                current = get(f"{LIVE}/{slug}/manifest.json?restored={plan['release_id']}")
                if current != old:
                    raise Stop("drill_restore", f"old manifest differs for {slug}")
                manifest = parse_manifest(old, slug)
                for key, info in manifest.objects.items():
                    body = get(f"{LIVE}/{slug}/{key}?restored={plan['release_id']}")
                    if hashlib.sha256(body).hexdigest() != info.sha256:
                        raise Stop("drill_restore", f"old object differs for {slug}/{key}")
            for slug in plan["regions"]:
                if slug in plan["completed"]:
                    plan["completed"].remove(slug)
            save_plan(plan)
            actual = json.loads(counter.read_text()).get(month, 0) - baseline
            ledger_close(private, month, plan["release_id"], actual)
            plan["status"] = "drill_complete"
            return plan
        command(
            "scripts/global_store_r2.py",
            "mark-released",
            "--revision",
            plan["revision"],
            "--caches",
            plan["caches"].get("prefix", ""),
            "--commit",
            plan.get("commit") or git("rev-parse", "HEAD").strip(),
            "--run-id",
            os.environ.get("GITHUB_RUN_ID", "local"),
            "--apply",
        )
        plan["completed"].append("mark-released")
        save_plan(plan)
        actual = json.loads(counter.read_text()).get(month, 0) - baseline
        ledger_close(private, month, plan["release_id"], actual)
    except Exception as failure:
        if isinstance(failure, Stop) and failure.gate == "time_budget":
            actual = json.loads(counter.read_text()).get(month, 0) - baseline
            ledger_close(private, month, plan["release_id"], actual)
        if (
            writing
            and plan["only"]
            and len(plan["only"]) <= 2
            and not (isinstance(failure, Stop) and failure.gate == "time_budget")
        ):
            try:
                command(
                    "scripts/region_release.py",
                    "restore",
                    "--release-id",
                    plan["release_id"],
                    "--apply",
                )
                command("scripts/region_release.py", "verify", "--release-id", plan["release_id"])
                for slug, old in originals.items():
                    if get(f"{LIVE}/{slug}/manifest.json?rollback={plan['release_id']}") != old:
                        raise Stop("auto_restore", f"restore failed for {slug}")
            except Exception as error:
                plan["needs_owner"] = True
                save_plan(plan)
                raise Stop("auto_restore", str(error)) from error
        elif writing and not (isinstance(failure, Stop) and failure.gate == "time_budget"):
            plan["needs_owner"] = True
        save_plan(plan)
        raise
    return plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--only", nargs="*", default=[])
    p.add_argument("--max-puts", type=int, default=110_000)
    p.add_argument("--mode", choices=("delta", "replay", "full"), default="delta")
    seed = sub.add_parser("seed")
    seed.add_argument("--month", required=True)
    seed.add_argument("--writes", type=int, required=True)
    sub.add_parser("pages-commit")
    sub.add_parser("wait-deploy").add_argument("--commit")
    sub.add_parser("promote")
    sub.add_parser("drill")
    sub.add_parser("watch")
    args = parser.parse_args(argv)
    state: dict = {}
    try:
        if args.action == "seed":
            ledger_seed(clients()[0], args.month, args.writes)
            state = {"seeded_month": args.month}
        elif args.action == "plan":
            state = make_plan(args.only, args.max_puts, args.mode)
        elif args.action == "watch":
            watch()
            return 0
        else:
            state = read("global_release_plan.json")
            if args.action == "pages-commit":
                state = pages_commit(state)
            elif args.action == "wait-deploy":
                if args.commit and args.commit != state.get("commit"):
                    raise Stop("commit", "commit SHA does not match plan")
                wait_deploy(state)
                state["deployed"] = True
            else:
                state = promote(state, drill=args.action == "drill")
            save_plan(state)
        report(state, "drill_complete" if state.get("status") == "drill_complete" else "ok")
        return 0
    except Stop as exc:
        report(state, exc.gate, str(exc))
        print(f"Release stopped at {exc.gate}: {exc}", file=sys.stderr)
        return exc.code
    except Exception as exc:
        report(state, "unexpected", str(exc))
        print(f"Release stopped: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
