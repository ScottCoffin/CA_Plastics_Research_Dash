"""Plan or apply an incremental Atlas region publish to Cloudflare R2."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import UTC
from functools import partial
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.region_export import validate_structure  # noqa: E402
from atlas.build.scope_budget import check_region  # noqa: E402
from atlas.build.scope_payloads import (  # noqa: E402
    EVIDENCE_BUNDLE_DIR,
    EVIDENCE_CORE,
    EVIDENCE_DETAIL_DIR,
    VIEWS,
    build_scope_payloads,
    expected_evidence_files,
    expected_scope_files,
    sync_scope_payloads,
)
from atlas.publish.r2 import (  # noqa: E402
    DEFAULT_CEILING,
    MANIFEST_KEY,
    PublishError,
    PublishPlan,
    PublishTarget,
    R2Client,
    load_credentials,
    publish_many,
    utc_now,
)
from atlas.publish.region_r2 import (  # noqa: E402
    AGGREGATE_SCOPES,
    build_aggregate_manifest,
    build_aggregate_shared_manifest,
    build_manifest,
    parse_manifest,
)
from atlas.publish.region_retire import (  # noqa: E402
    RetirePlan,
    apply_retirement,
    prepare_retirement,
)
from atlas.publish.shadow import (  # noqa: E402
    LeaseConflict,
    ShadowPublisher,
    validate_namespace,
)
from atlas.publish.shadow import Scope as ShadowScope  # noqa: E402
from atlas.regions.atlas import REGISTRY_RELPATH, atlas_regions  # noqa: E402
from atlas.regions.hosting import PILOTS  # noqa: E402
from atlas.regions.registry import load_registry  # noqa: E402

PUBLIC_MANIFEST = "https://data.plastiverse.live/regions/{slug}/manifest.json"
SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _http_get(url: str, *, timeout: int = 20):
    request = Request(  # noqa: S310 - public manifests use the fixed HTTPS host
        url,
        headers={
            "User-Agent": "Plastiverse-Atlas-R2/1.0",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    return urlopen(request, timeout=timeout)  # noqa: S310 - public manifests use the fixed HTTPS host


def capture_previous_manifests(
    slugs: list[str], destination: Path, *, getter=_http_get, retries: int = 3
) -> dict[str, dict[str, object]]:
    """Capture anonymous public manifests with bounded retries and safe metadata only."""
    if retries < 1 or retries > 5:
        raise ValueError("manifest retries must be between 1 and 5")
    result: dict[str, dict[str, object]] = {}
    for slug in slugs:
        if slug != "_shared" and SLUG_RE.fullmatch(slug) is None:
            raise PublishError(f"Invalid region slug: {slug!r}.")
        url = PUBLIC_MANIFEST.format(slug=slug)
        error = "manifest unavailable"
        for attempt in range(retries):
            try:
                response = getter(url, timeout=20)
                with response:
                    raw = response.read()
                    headers = {k.lower(): v for k, v in response.headers.items()}
                parsed = parse_manifest(raw, slug=slug)
                if not parsed.objects:
                    raise PublishError(f"Invalid public manifest for {slug}.")
                target = destination / slug / MANIFEST_KEY
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                metadata = {
                    "url": url,
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "cache_control": headers.get("cache-control"),
                    "etag": headers.get("etag"),
                    "last_modified": headers.get("last-modified"),
                }
                (target.parent / "capture.json").write_text(
                    json.dumps(metadata, sort_keys=True, indent=2) + "\n", encoding="utf-8"
                )
                result[slug] = {"status": "captured", **metadata}
                break
            except HTTPError as exc:
                error = f"HTTP {exc.code}"
                if exc.code == 404 and (slug in AGGREGATE_SCOPES or slug == "_shared"):
                    raw = (
                        json.dumps(
                            {
                                "schema": "atlas-region-manifest-v1",
                                "region": slug,
                                "objects": {},
                                "baseline": "empty",
                            },
                            sort_keys=True,
                            separators=(",", ":"),
                        )
                        + "\n"
                    ).encode()
                    target = destination / slug / MANIFEST_KEY
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(raw)
                    metadata = {"url": url, "sha256": hashlib.sha256(raw).hexdigest()}
                    (target.parent / "capture.json").write_text(
                        json.dumps(metadata, sort_keys=True, indent=2) + "\n", encoding="utf-8"
                    )
                    result[slug] = {"status": "captured", "baseline": "empty", **metadata}
                    break
                if exc.code != 429 and not 500 <= exc.code <= 599:
                    break
            except (OSError, ValueError, PublishError) as exc:
                error = (
                    str(exc) if isinstance(exc, PublishError) else "invalid or unavailable response"
                )
                if isinstance(exc, PublishError):
                    break
            if attempt + 1 < retries:
                time.sleep(min(2**attempt, 4))
        if slug not in result:
            result[slug] = {"status": "incomplete", "error": error}
    return result


def _retire_days(value: str) -> int:
    match = re.fullmatch(r"([0-9]+)d", value)
    if match is None or int(match.group(1)) < 7:
        raise argparse.ArgumentTypeError(
            "retirement age must be an integer day count of at least 7d"
        )
    return int(match.group(1))


def _worker_count(requested: int | None, *, shadow: bool) -> int:
    return requested if requested is not None else (32 if shadow else 1)


def _preflight_remote_retirement(budget, publish_puts: int, plans: list[RetirePlan]) -> None:
    writes = publish_puts + sum(len(plan.deletes) for plan in plans)
    writes += sum(plan.ledger_changed for plan in plans)
    try:
        budget.preflight(writes)
    except PublishError as exc:
        raise PublishError(f"Remote preflight stop: plan cannot finish: {exc}") from None


def _check_max_deletes(plans: list[RetirePlan], maximum: int) -> int:
    deletes = sum(len(plan.deletes) for plan in plans)
    if deletes > maximum:
        raise PublishError(
            f"Retirement would exceed --max-deletes ({maximum:,}); all regions left untouched."
        )
    return deletes


def _check_scope_views(folder: Path, slug: str) -> None:
    """Stop before publishing when views/ was built from an older index.json (check mode).

    Legacy exports have no views/ folder; the manifest check above covers those.
    """
    if not (folder / "views").is_dir():
        return
    try:
        files = build_scope_payloads(folder, slug)
        changes = sync_scope_payloads(folder / "views", files, check=True)
        # Snapshots from before the Evidence view have no evidence files at all; a partial
        # evidence namespace (shards without a core) is still reported.
        evidence_dirs = [
            folder / "views" / name for name in (EVIDENCE_DETAIL_DIR, EVIDENCE_BUNDLE_DIR)
        ]
        if not (folder / "views" / EVIDENCE_CORE).is_file() and not any(
            path.is_dir() and any(path.iterdir()) for path in evidence_dirs
        ):
            changes = [
                key
                for key in changes
                if key.name != EVIDENCE_CORE and EVIDENCE_DETAIL_DIR not in key.parts
            ]
    except (OSError, ValueError, KeyError) as error:
        raise PublishError(f"Cannot check views for {slug}: {error}") from error
    if changes:
        raise PublishError(
            f"Stale views for {slug}: {changes[0]} differs from index.json. "
            f"Rebuild with: py -3.14 scripts/build_scope_payloads.py --region {slug}"
        )


def _validate_evidence_snapshot(folder: Path, manifest, slug: str) -> None:
    """Refuse an R2 manifest that includes an incomplete evidence snapshot."""
    core_key = f"views/{EVIDENCE_CORE}"
    prefixes = (f"views/{EVIDENCE_DETAIL_DIR}/", f"views/{EVIDENCE_BUNDLE_DIR}/")
    shard_keys = {key for key in manifest.objects if key.startswith(prefixes)}
    if core_key not in manifest.objects:
        if shard_keys:
            raise PublishError(f"Evidence shards without a core for {slug}: {min(shard_keys)}.")
        return
    try:
        core = json.loads((folder / core_key).read_bytes())
        expected = {f"views/{key}" for key in expected_evidence_files(core)}
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise PublishError(f"Invalid evidence snapshot for {slug}: {error}") from error
    if missing := expected - manifest.objects.keys():
        raise PublishError(f"Incomplete evidence snapshot for {slug}: missing {min(missing)}.")
    if extra := shard_keys - expected:
        raise PublishError(f"Unexpected evidence file for {slug}: {min(extra)}.")


def _publish_shadow(args) -> int:
    """Build validated candidate manifests and dispatch the isolated shadow publisher."""
    validate_namespace(args.shadow_namespace)
    if args.apply and not args.allow_shadow_apply:
        raise PublishError("Shadow --apply requires --allow-shadow-apply.")
    if not (args.remote or args.apply):
        raise PublishError("Shadow publishing requires --remote or --apply.")
    if (
        args.run_id is None
        or args.run_attempt is None
        or not args.revision_id
        or not args.input_digest
    ):
        raise PublishError(
            "Shadow publishing requires run ID, attempt, revision ID and input digest."
        )
    root = args.root.resolve()
    exported = {region.slug: region for region in atlas_regions(root)}
    slugs = (
        [slug for slug, region in exported.items() if region.hosting_tier == "r2"]
        if args.all
        else list(dict.fromkeys(args.region or []))
    )
    aggregate_slugs = (
        sorted(AGGREGATE_SCOPES)
        if args.aggregate_all
        else list(dict.fromkeys(args.aggregate or []))
    )
    if invalid := sorted(set(aggregate_slugs) - AGGREGATE_SCOPES):
        raise PublishError(f"Unknown aggregate scope(s): {', '.join(invalid)}.")
    if not slugs and not aggregate_slugs:
        raise PublishError("No shadow scopes selected.")
    registry = load_registry(root / REGISTRY_RELPATH)
    scopes = []
    for slug in slugs:
        region = exported.get(slug)
        if region is None or region.hosting_tier != "r2":
            raise PublishError(f"{slug} is not an exported R2 region.")
        data_dir = registry.get(slug).site_data_dir
        if data_dir is None:
            raise PublishError(f"No export directory for {slug}.")
        folder = root / data_dir
        _check_scope_views(folder, slug)
        manifest = build_manifest(folder, slug)
        _validate_evidence_snapshot(folder, manifest, slug)
        if problems := validate_structure(folder):
            raise PublishError(f"Invalid export for {slug}: {problems[0]}")
        scopes.append(ShadowScope(slug, folder, manifest))
    if aggregate_slugs:
        if args.aggregate_root is None:
            raise PublishError("--aggregate-root is required with --aggregate-all.")
        aggregate_root = args.aggregate_root.resolve()
        shared = aggregate_root / "shared"
        scopes.append(ShadowScope("shared", shared, build_aggregate_shared_manifest(shared), True))
        for slug in aggregate_slugs:
            folder = aggregate_root / slug
            scopes.append(ShadowScope(slug, folder, build_aggregate_manifest(folder, slug), True))
    client = R2Client(load_credentials(root / ".env"), "")
    publisher = ShadowPublisher(
        client,
        args.shadow_namespace,
        scopes,
        run_id=args.run_id,
        run_attempt=args.run_attempt,
        revision_id=args.revision_id,
        input_digest=args.input_digest,
        baseline=args.shadow_baseline,
        max_writes=args.max_writes,
        workers=_worker_count(args.workers, shadow=True),
    )
    try:
        result = publisher.run(apply=args.apply)
    except Exception as exc:
        result = publisher._report("failed")
        result["error"] = str(exc)
        if args.report_json:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            args.report_json.write_text(
                json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
            args._shadow_report_written = True
        raise
    if args.report_json:
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    print(
        f"Shadow {result['status']}: {result['puts']['objects']} object PUTs, "
        f"{result['puts']['manifests']} manifest PUTs."
    )
    return 3 if result["status"] == "quota_stop" else 0


def _write_shadow_error_report(args, error: str) -> None:
    if (
        args.shadow_namespace is None
        or args.report_json is None
        or getattr(args, "_shadow_report_written", False)
    ):
        return
    value = {
        "schema": "global-shadow-plan.v1",
        "namespace": args.shadow_namespace,
        "release_id": None,
        "idempotency_key": None,
        "baseline": bool(args.shadow_baseline),
        "status": "failed",
        "puts": {"objects": 0, "manifests": 0, "release_index": 0, "ledger": 0, "head": 0},
        "class_a_attempts": 0,
        "class_b_reads": 0,
        "upload_bytes": 0,
        "live_keys_touched": 0,
        "error": error,
    }
    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    args._shadow_report_written = True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--region", action="append", help="region slug (repeatable)")
    selection.add_argument("--all", action="store_true", help="all exported regions on R2")
    aggregate_selection = parser.add_mutually_exclusive_group()
    aggregate_selection.add_argument(
        "--aggregate", action="append", help="aggregate scope slug (repeatable)"
    )
    aggregate_selection.add_argument(
        "--aggregate-all", action="store_true", help="all aggregate scopes"
    )
    parser.add_argument("--aggregate-root", type=Path, help="Slice 4 output root")
    parser.add_argument(
        "--allow-aggregate-apply",
        action="store_true",
        help="allow future aggregate upload execution",
    )
    parser.add_argument(
        "--trial", action="store_true", help="publish one Pages pilot to test its R2 prefix"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="compare with R2 and upload changes")
    mode.add_argument("--remote", action="store_true", help="dry run using current R2 manifests")
    mode.add_argument(
        "--previous-manifests", type=Path, help="dry run using <dir>/<slug>/manifest.json"
    )
    parser.add_argument(
        "--capture-previous-manifests",
        type=Path,
        help="GET public manifests into this directory, then use them as the dry-run baseline",
    )
    parser.add_argument("--report-json", type=Path, help="write the per-slug PUT plan as JSON")
    parser.add_argument("--shadow-namespace", help="publish to an isolated global shadow namespace")
    parser.add_argument(
        "--shadow-baseline", action="store_true", help="upload every baseline object"
    )
    parser.add_argument("--allow-shadow-apply", action="store_true", help="authorize shadow writes")
    parser.add_argument("--run-id")
    parser.add_argument("--run-attempt", type=int)
    parser.add_argument("--revision-id")
    parser.add_argument("--input-digest")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--counter", type=Path, help="default: data/interim/r2_writes.json")
    parser.add_argument("--ceiling", type=int, default=DEFAULT_CEILING)
    parser.add_argument("--max-writes", type=int, help="aggregate Class A attempt cap for this run")
    parser.add_argument("--retire-older-than", type=_retire_days, metavar="Nd")
    parser.add_argument("--max-deletes", type=int, default=2000)
    parser.add_argument(
        "--workers", type=int, help="parallel publish workers (live default 1, shadow default 32)"
    )
    parser.add_argument("--full-rewrite", action="store_true", help="republish all current objects")
    args = parser.parse_args(argv)
    if args.shadow_namespace is not None:
        try:
            validate_namespace(args.shadow_namespace)
        except PublishError as exc:
            print(f"Publish stopped: {exc}", file=sys.stderr)
            return 1
    if not (args.region or args.all or args.aggregate or args.aggregate_all):
        parser.error("select --region/--all and/or --aggregate/--aggregate-all")
    if (args.aggregate or args.aggregate_all) and args.aggregate_root is None:
        parser.error("--aggregate-root is required with aggregate selection")
    if args.apply and (args.aggregate or args.aggregate_all) and not args.allow_aggregate_apply:
        if args.shadow_namespace is None:
            parser.error("aggregate --apply requires --allow-aggregate-apply (Slice 6 gate)")
    if args.retire_older_than is not None and not (args.apply or args.remote):
        parser.error("--retire-older-than requires --apply or --remote.")
    if args.capture_previous_manifests and (args.apply or args.remote or args.previous_manifests):
        parser.error("--capture-previous-manifests is an offline public-manifest dry-run mode.")
    if args.max_deletes < 0:
        parser.error("--max-deletes must be nonnegative.")
    if args.trial and (not args.region or len(args.region) != 1 or args.region[0] not in PILOTS):
        parser.error("--trial requires one committed country pilot via --region.")
    if not 0 <= args.ceiling <= DEFAULT_CEILING or (
        args.max_writes is not None and args.max_writes < 0
    ):
        parser.error(
            f"The monthly ceiling must be between 0 and {DEFAULT_CEILING:,}. "
            "Limits are nonnegative."
        )

    try:
        if args.shadow_namespace is not None:
            return _publish_shadow(args)
        root = args.root.resolve()
        counter = args.counter if args.counter is not None else root / "data/interim/r2_writes.json"
        exported = {region.slug: region for region in atlas_regions(root)}
        slugs = (
            [slug for slug, region in exported.items() if region.hosting_tier == "r2"]
            if args.all
            else list(dict.fromkeys(args.region or []))
        )
        aggregate_slugs = (
            sorted(AGGREGATE_SCOPES)
            if args.aggregate_all
            else list(dict.fromkeys(args.aggregate or []))
        )
        if invalid := sorted(set(aggregate_slugs) - AGGREGATE_SCOPES):
            raise PublishError(f"Unknown aggregate scope(s): {', '.join(invalid)}.")
        if not slugs and not aggregate_slugs:
            print("No exported R2 regions to publish.")
            return 0
        captured: dict[str, dict[str, object]] = {}
        if args.capture_previous_manifests:
            capture_slugs = [*slugs, *aggregate_slugs]
            if aggregate_slugs:
                capture_slugs.append("_shared")
            captured = capture_previous_manifests(capture_slugs, args.capture_previous_manifests)
            args.previous_manifests = args.capture_previous_manifests
            missing = [slug for slug, row in captured.items() if row["status"] != "captured"]
            if missing:
                raise PublishError(f"Missing or invalid public baseline for {', '.join(missing)}.")
        registry = load_registry(root / REGISTRY_RELPATH)
        credentials = load_credentials(root / ".env") if args.apply or args.remote else None
        targets = []
        names = {}
        for slug in slugs:
            region = exported.get(slug)
            if region is None:
                raise PublishError(
                    f"No export for registry region {slug!r}. Run the region batch first."
                )
            if region.hosting_tier != "r2" and not args.trial:
                raise PublishError(f"{slug} is hosted on Pages.")
            data_dir = registry.get(slug).site_data_dir
            assert data_dir is not None  # noqa: S101 - R2 registry entries have a data directory
            folder = root / data_dir
            _check_scope_views(folder, slug)
            manifest = build_manifest(folder, slug)
            _validate_evidence_snapshot(folder, manifest, slug)
            # EM-SCOPE-1: never publish a scope whose first data is over the payload budget.
            # Exports from before the scope views have no views/ and keep their legacy pages.
            budget = check_region(folder, slug) if (folder / "views").is_dir() else []
            if over := [r for r in budget if r.status == "fail"]:
                raise PublishError(
                    f"Over the payload budget for {slug}: {over[0].view} ({over[0].reason})."
                )
            # The manifest recursively includes views/. Legacy exports may have none.
            if any(key.startswith("views/") for key in manifest.objects):
                for view in VIEWS:
                    try:
                        summary = json.loads((folder / f"views/{view}_summary.json").read_bytes())
                        expected = {f"views/{key}" for key in expected_scope_files(view, summary)}
                    except (OSError, ValueError, KeyError, TypeError) as error:
                        raise PublishError(
                            f"Invalid {view} snapshot for {slug}: {error}"
                        ) from error
                    if missing := expected - manifest.objects.keys():
                        raise PublishError(
                            f"Incomplete {view} snapshot for {slug}: missing {min(missing)}."
                        )
            if problems := validate_structure(folder):
                raise PublishError(f"Invalid export for {slug}: {problems[0]}")
            previous = (
                args.previous_manifests / slug / MANIFEST_KEY if args.previous_manifests else None
            )
            if previous is not None and not previous.is_file():
                raise PublishError(f"Missing previous manifest for {slug}: {previous}")
            client = R2Client(credentials, f"regions/{slug}/") if credentials else None
            targets.append(
                PublishTarget(
                    folder, manifest, partial(parse_manifest, slug=slug), client, previous
                )
            )
            names[folder] = slug

        if aggregate_slugs:
            aggregate_root = args.aggregate_root.resolve()
            shared_folder = aggregate_root / "shared"
            if not shared_folder.is_dir():
                raise PublishError(f"Missing aggregate shared detail tree: {shared_folder}")
            shared_manifest = build_aggregate_shared_manifest(shared_folder)
            shared_baseline = (
                args.previous_manifests / "_shared" / MANIFEST_KEY
                if args.previous_manifests
                else None
            )
            shared_client = R2Client(credentials, "regions/_shared/") if credentials else None
            targets.append(
                PublishTarget(
                    shared_folder,
                    shared_manifest,
                    partial(parse_manifest, slug="_shared"),
                    shared_client,
                    shared_baseline,
                    aggregate=True,
                )
            )
            names[shared_folder] = "_shared"
            for slug in aggregate_slugs:
                folder = aggregate_root / slug
                manifest = build_aggregate_manifest(folder, slug)
                previous = (
                    args.previous_manifests / slug / MANIFEST_KEY
                    if args.previous_manifests
                    else None
                )
                client = R2Client(credentials, f"regions/{slug}/") if credentials else None
                targets.append(
                    PublishTarget(
                        folder,
                        manifest,
                        partial(parse_manifest, slug=slug),
                        client,
                        previous,
                        aggregate=True,
                    )
                )
                names[folder] = slug

        publish_plans: list[PublishPlan] = []
        report_regions: dict[str, dict[str, object]] = {}

        def report(target: PublishTarget, plan: PublishPlan) -> None:
            publish_plans.append(plan)
            slug = names[target.folder]
            previous = target.previous_path.read_bytes() if target.previous_path else None
            old_manifest = parse_manifest(previous, slug=slug) if previous is not None else None
            removed = (
                sorted(set(old_manifest.objects) - set(target.manifest.objects))
                if old_manifest
                else []
            )
            changed = list(plan.shards)
            timestamp_names = {
                "countries.json",
                "overview.json",
                "index.json",
                "institutions.json",
                "inst_tiers.json",
                "manifest.json",
                "network.json",
                "search_index.json",
                "topics_timeseries.json",
                "topic_bursts.json",
                "ambassador_institutions.json",
                "ambassador_cases.json",
                "graphs_manifest.json",
            }
            report_regions[slug] = {
                "puts": plan.write_count,
                "bytes": plan.bytes,
                "object_puts": len(changed),
                "already_uploaded": plan.already_uploaded,
                "manifest_put": bool(plan.write_count and plan.write_count > len(changed)),
                "changed_objects": changed,
                "removed_references": removed,
                "timestamp_churn": [key for key in changed if Path(key).name in timestamp_names],
                "timestamp_churn_basis": (
                    "allowlisted changes are candidates; prior object bytes are unavailable"
                ),
            }
            resumed = (
                f"; {plan.already_uploaded:,} objects already uploaded by an interrupted run"
                if plan.already_uploaded
                else ""
            )
            print(f"{slug}: {plan.write_count:,} PUTs, {plan.bytes:,} bytes{resumed}")

        if not args.apply and not (args.remote or args.previous_manifests):
            print("Offline dry run: counting all files and manifests as new.")
        now = utc_now
        retirement: list[tuple[PublishTarget, RetirePlan]] = []

        def retire(budget) -> None:
            if args.retire_older_than is None:
                return
            for target in targets:
                assert target.client is not None  # noqa: S101 - remote targets have clients
                plan = prepare_retirement(
                    target.client,
                    slug=names[target.folder],
                    local_keys=set(target.manifest.objects),
                    today=now().astimezone(UTC).date(),
                    days=args.retire_older_than,
                    budget=budget,
                )
                retirement.append((target, plan))
            delete_count = _check_max_deletes([plan for _, plan in retirement], args.max_deletes)
            ledger_puts = sum(plan.ledger_changed for _, plan in retirement)
            if args.remote:
                publish_puts = sum(plan.write_count for plan in publish_plans)
                _preflight_remote_retirement(budget, publish_puts, [plan for _, plan in retirement])
            else:
                budget.preflight(delete_count + ledger_puts)
                for target, plan in retirement:
                    assert target.client is not None  # noqa: S101 - remote targets have clients
                    apply_retirement(target.client, plan, budget)
            for target, plan in retirement:
                slug = names[target.folder]
                print(
                    f"{slug}: retire {len(plan.deletes)} deletes, "
                    f"{plan.tracked_count} orphans tracked, {len(plan.new)} new"
                )
                if args.remote:
                    for key in plan.deletes:
                        print(f"  would delete {key}")
                    for key in plan.new:
                        print(f"  would record {key}")

        plans = publish_many(
            targets,
            counter,
            apply=args.apply,
            full_rewrite=args.full_rewrite,
            ceiling=args.ceiling,
            max_writes=args.max_writes,
            report=report,
            workers=_worker_count(args.workers, shadow=False),
            after_publish=retire if args.retire_older_than is not None else None,
        )
        if args.report_json and args.shadow_namespace is None:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            report_data = {
                "complete": True,
                "regions": report_regions,
                "totals": {
                    "puts": sum(plan.write_count for plan in plans),
                    "bytes": sum(plan.bytes for plan in plans),
                    "removed_references": sum(
                        len(row["removed_references"]) for row in report_regions.values()
                    ),
                },
            }
            args.report_json.write_text(
                json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
    except LeaseConflict as exc:
        _write_shadow_error_report(args, str(exc))
        print(f"Publish stopped: {exc}", file=sys.stderr)
        return 4
    except (PublishError, ValueError) as exc:
        _write_shadow_error_report(args, str(exc))
        if args.report_json and args.shadow_namespace is None:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            args.report_json.write_text(
                json.dumps(
                    {
                        "complete": False,
                        "error": str(exc),
                        "regions": locals().get("captured", {}),
                        "totals": {},
                    },
                    indent=2,
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
        prefix = "" if str(exc).startswith("Remote preflight stop:") else "Publish stopped: "
        print(f"{prefix}{exc}", file=sys.stderr)
        return 1
    except OSError:
        _write_shadow_error_report(args, "could not read or update publish data")
        print("Publish stopped: could not read or update publish data.", file=sys.stderr)
        return 1
    action = "Published" if args.apply else "Dry run"
    print(
        f"{action}: {sum(plan.write_count for plan in plans):,} PUTs across {len(plans)} regions."
    )
    if args.retire_older_than is not None:
        print(
            f"Retirement total: {sum(len(plan.deletes) for _, plan in retirement):,} deletes, "
            f"{sum(plan.tracked_count for _, plan in retirement):,} orphans tracked, "
            f"{sum(len(plan.new) for _, plan in retirement):,} new across "
            f"{len(retirement)} regions."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
