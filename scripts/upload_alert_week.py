"""Upload one weekly alert file to the Worker API (ALERTS-GLOBAL slice 3).

    py -3.14 scripts/upload_alert_week.py --file alerts_week.json --dry-run
    ALERTS_UPLOAD_SECRET=... py -3.14 scripts/upload_alert_week.py --file alerts_week.json

Without ``ALERTS_UPLOAD_SECRET`` a live run prints a notice and exits 0. ``--dry-run`` only
validates the file and prints the chunk plan; it needs no secret and makes no requests.
Protocol and retry rules: ``src/atlas/alerts/upload.py``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from atlas.alerts import upload  # noqa: E402

DEFAULT_BASE = "https://api.plastiverse.live"
TIMEOUT_SECONDS = 30


def http_post(url: str, body: Mapping[str, Any], headers: Mapping[str, str]) -> tuple[int, str]:
    """POST JSON with urllib. HTTP error statuses are returned, not raised."""

    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST")
    request.add_header("Content-Type", "application/json")
    for name, value in headers.items():
        request.add_header(name, value)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read(500).decode("utf-8", errors="replace")


def plan_summary(payload: Mapping[str, Any], sequence: Sequence[Mapping[str, Any]]) -> str:
    works = [chunk for chunk in sequence if chunk["kind"] == "works"]
    sources = [chunk for chunk in sequence if chunk["kind"] == "sources"]
    return "\n".join(
        [
            f"week_start: {payload['week_start']}",
            f"build_id: {payload['checksum']}",
            f"status: {payload['status']}",
            f"works: {payload['count']} in {len(works)} chunk(s)",
            f"sources: {len(payload['sources'])} in {len(sources)} chunk(s)",
            f"requests: {len(sequence)} chunk(s) + 1 publish",
        ]
    )


def write_status(
    path: Path | None, *, uploaded: bool, week_start: str | None, works: int | None, reason: str
) -> None:
    if path is None:
        return
    status = {
        "schema": "alerts-feed-status.v1",
        "uploaded": uploaded,
        "week_start": week_start,
        "works": works,
        "reason": reason,
    }
    path.write_text(json.dumps(status, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", required=True, type=Path, help="alerts-week-v1 JSON file")
    parser.add_argument(
        "--base",
        default=os.environ.get("ALERTS_API_BASE") or DEFAULT_BASE,
        help="Worker API base URL",
    )
    parser.add_argument("--dry-run", action="store_true", help="print the plan, post nothing")
    parser.add_argument("--status-out", type=Path, help="write machine-readable upload status JSON")
    args = parser.parse_args(argv)

    try:
        payload = json.loads(args.file.read_text(encoding="utf-8"))
        upload.validate_payload(payload)
    except (OSError, ValueError, KeyError, upload.UploadError) as error:
        print(f"error: {args.file} is not a valid alert week: {error}", file=sys.stderr)
        write_status(
            args.status_out, uploaded=False, week_start=None, works=None, reason="invalid_file"
        )
        return 1

    week_start = payload.get("week_start")
    works = payload.get("count")

    if args.dry_run:
        print(plan_summary(payload, upload.plan_chunks(payload)))
        write_status(
            args.status_out, uploaded=False, week_start=week_start, works=works, reason="dry_run"
        )
        return 0

    secret = os.environ.get("ALERTS_UPLOAD_SECRET", "")
    if not secret:
        print("::notice::ALERTS_UPLOAD_SECRET is not set; the alert week is not uploaded.")
        write_status(
            args.status_out,
            uploaded=False,
            week_start=week_start,
            works=works,
            reason="no_upload_secret",
        )
        return 0

    try:
        sent = upload.upload(payload, args.base, secret, post=http_post)
    except upload.WeekReadyError:
        # A repeated or late run builds slightly different data; readers keep the first build.
        print(f"::notice::week {week_start} is already published; this build is not needed.")
        write_status(
            args.status_out,
            uploaded=True,
            week_start=week_start,
            works=works,
            reason="already_published",
        )
        return 0
    except upload.UploadError as error:
        print(f"error: upload failed: {error}", file=sys.stderr)
        write_status(
            args.status_out,
            uploaded=False,
            week_start=week_start,
            works=works,
            reason="upload_failed",
        )
        return 1
    print(
        f"uploaded week {payload['week_start']}: {sent['chunks']} chunk(s), "
        f"{sent['works']} works, {sent['sources']} sources; published"
    )
    write_status(
        args.status_out,
        uploaded=True,
        week_start=week_start,
        works=sent["works"],
        reason="uploaded",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
