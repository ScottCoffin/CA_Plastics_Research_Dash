"""Upload one weekly alert file to the Worker API (ALERTS-GLOBAL slice 3).

Pure logic: payload validation, chunk planning, retry rules and the upload sequence. HTTP
is injected as ``post(url, json, headers) -> (status, body)`` so the rules are testable
offline. The real transport lives in ``scripts/upload_alert_week.py``.

Protocol: ``POST {base}/alerts/feed/chunk`` for each works chunk, then the sources chunks,
then ``POST {base}/alerts/feed/publish``. Each request carries ``Authorization: Bearer``.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from atlas.alerts import feed

CHUNK_SIZE = 200
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (2, 4)
USER_AGENT = "plastiverse-alerts-upload"
# Statuses that stop the run at once; the message explains what to fix.
STOP_STATUSES = {
    400: "the Worker rejected the request (bad payload)",
    401: "the upload secret was rejected (check ALERTS_UPLOAD_SECRET)",
    403: "the upload secret lacks permission (check ALERTS_UPLOAD_SECRET)",
    409: "a different build is already ready for this week",
}

Post = Callable[[str, Mapping[str, Any], Mapping[str, str]], tuple[int, Any]]


class UploadError(Exception):
    """The payload is invalid, or the Worker refused or failed the upload."""


class WeekReadyError(UploadError):
    """The Worker already serves another finished build of this week and keeps it."""


def validate_payload(payload: Mapping[str, Any]) -> None:
    """Raise ``UploadError`` unless the file is a well-formed, checksummed week."""

    if payload.get("schema_version") != feed.SCHEMA_VERSION:
        raise UploadError(
            f"schema_version {payload.get('schema_version')!r} is not {feed.SCHEMA_VERSION!r}"
        )
    works = payload.get("works")
    sources = payload.get("sources")
    if not isinstance(works, list) or not isinstance(sources, list):
        raise UploadError("works and sources must be lists")
    if payload.get("status") not in feed.RUN_STATUSES:
        raise UploadError(f"unknown status {payload.get('status')!r}")
    if payload.get("count") != len(works):
        raise UploadError(f"count {payload.get('count')!r} does not match {len(works)} works")
    if payload.get("checksum") != feed.checksum(works, sources):
        raise UploadError("checksum mismatch: the file does not match its recorded checksum")


def _chunks(kind: str, items: Sequence[Any], size: int) -> list[dict[str, Any]]:
    total = math.ceil(len(items) / size)
    return [
        {
            "kind": kind,
            "chunk": index,
            "total_chunks": total,
            "items": list(items[start : start + size]),
        }
        for index, start in enumerate(range(0, len(items), size))
    ]


def plan_chunks(payload: Mapping[str, Any], size: int = CHUNK_SIZE) -> list[dict[str, Any]]:
    """Chunk bodies for the works then the sources, each in file order (deterministic)."""

    if size < 1:
        raise ValueError("chunk size must be at least 1")
    works = _chunks("works", payload["works"], size)
    sources = _chunks("sources", payload["sources"], size)
    bodies = works + sources
    for body in bodies:
        body["week_start"] = payload["week_start"]
        body["build_id"] = payload["checksum"]
    return bodies


def publish_body(payload: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "week_start": payload["week_start"],
        "build_id": payload["checksum"],
        "status": payload["status"],
        "count": payload["count"],
        "sources_count": len(payload["sources"]),
        "query_version": payload["query_version"],
        "taxonomy_version": payload["taxonomy_version"],
    }


def _redact(text: str, secret: str) -> str:
    return text.replace(secret, "***") if secret else text


def _post_with_retry(
    post: Post,
    url: str,
    body: Mapping[str, Any],
    headers: Mapping[str, str],
    *,
    secret: str,
    sleep: Callable[[float], None],
) -> None:
    label = url.rsplit("/", 1)[-1]
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            status, reply = post(url, body, headers)
        except OSError as error:
            # Connection errors and timeouts are retried; the message never carries the secret.
            reason = _redact(type(error).__name__, secret)
            if attempt == MAX_ATTEMPTS:
                raise UploadError(f"{label}: connection failed after {attempt} attempts ({reason})")
            sleep(BACKOFF_SECONDS[attempt - 1])
            continue
        if 200 <= status < 300:
            return
        if status == 409 and "week_frozen" in str(reply):
            raise WeekReadyError(f"{label}: HTTP 409, {STOP_STATUSES[409]}")
        if status in STOP_STATUSES:
            raise UploadError(f"{label}: HTTP {status}, {STOP_STATUSES[status]}")
        retryable = status == 429 or status >= 500
        if not retryable or attempt == MAX_ATTEMPTS:
            raise UploadError(f"{label}: HTTP {status}" + (" after retries" if retryable else ""))
        sleep(BACKOFF_SECONDS[attempt - 1])


def upload(
    payload: Mapping[str, Any],
    base: str,
    secret: str,
    *,
    post: Post,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, int]:
    """Validate, then post every chunk and publish. Returns counts of what was sent."""

    if not secret:
        raise UploadError("ALERTS_UPLOAD_SECRET is empty")
    validate_payload(payload)
    root = base.rstrip("/")
    headers = {"Authorization": f"Bearer {secret}", "User-Agent": USER_AGENT}
    bodies = plan_chunks(payload)
    for body in bodies:
        _post_with_retry(
            post, f"{root}/alerts/feed/chunk", body, headers, secret=secret, sleep=sleep
        )
    _post_with_retry(
        post,
        f"{root}/alerts/feed/publish",
        publish_body(payload),
        headers,
        secret=secret,
        sleep=sleep,
    )
    return {
        "chunks": len(bodies),
        "works": len(payload["works"]),
        "sources": len(payload["sources"]),
    }
