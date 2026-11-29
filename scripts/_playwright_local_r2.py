"""Serve local copies of R2-hosted Atlas data to an offline Playwright preview."""

from __future__ import annotations

import mimetypes
from pathlib import Path
from urllib.parse import unquote, urlsplit

DATA_HOST = "data.plastiverse.live"
REGION_PREFIX = "/regions/"
GX3_PREFIX = "/gx3/"


def _safe_file(root: Path, relative: str) -> Path | None:
    """Resolve a URL-relative file under root, rejecting traversal and unsafe segments."""
    parts = relative.split("/")
    if not relative or any(part in {"", ".", ".."} for part in parts):
        return None
    if any("\\" in part or ":" in part for part in parts):
        return None
    base = root.resolve()
    candidate = (base / Path(*parts)).resolve()
    if not candidate.is_relative_to(base):
        return None
    return candidate


def fulfill_local_r2(route, request, assembled: Path, author_shards: Path | None = None) -> bool:
    """Handle one official R2 request locally; return False when it should pass through.

    Region objects are rooted at ``<assembled>/data``. GX-3 objects are rooted at the optional
    author-shard directory; absent local GX-3 files continue to the original request.
    """
    parsed = urlsplit(request.url)
    if parsed.scheme != "https" or parsed.hostname != DATA_HOST:
        return False
    url_path = unquote(parsed.path)

    if url_path.startswith(REGION_PREFIX):
        relative = url_path[len(REGION_PREFIX) :]
        path = _safe_file(assembled / "data", relative)
        if path is None or not path.is_file():
            route.fulfill(
                status=404,
                body="Not found",
                content_type="text/plain",
                headers={"Access-Control-Allow-Origin": "*"},
            )
            return True
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        route.fulfill(
            status=200,
            body=path.read_bytes(),
            content_type=content_type,
            headers={"Access-Control-Allow-Origin": "*"},
        )
        return True

    if url_path.startswith(GX3_PREFIX) and author_shards is not None:
        relative = url_path[len(GX3_PREFIX) :]
        path = _safe_file(author_shards, relative)
        if path is not None and path.is_file():
            content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            route.fulfill(
                status=200,
                body=path.read_bytes(),
                content_type=content_type,
                headers={"Access-Control-Allow-Origin": "*"},
            )
            return True
        return False

    return False


def install_local_r2_routes(context, assembled: Path, author_shards: Path | None = None) -> None:
    """Install local fulfilment routes on a Playwright page or browser context."""

    def handler(route, request) -> None:
        if not fulfill_local_r2(route, request, assembled, author_shards):
            route.continue_()

    context.route(f"https://{DATA_HOST}/regions/**", handler)
    context.route(f"https://{DATA_HOST}/gx3/**", handler)
