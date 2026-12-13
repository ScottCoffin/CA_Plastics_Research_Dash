"""Incrementally publish GX-3 JSON objects to R2 with a local Class A write budget."""

from __future__ import annotations

import hmac
import json
import os
import re
import tempfile
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError
from urllib.parse import parse_qsl, quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from defusedxml import ElementTree

if os.name == "nt":
    import msvcrt
else:
    import fcntl

DEFAULT_CEILING = 800_000
MANIFEST_KEY = "manifest.json"
MANIFEST_SCHEMA = "gx3-author-manifest-v1"
ENV_KEYS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")
AUTHOR_KEY = re.compile(r"authors/([0-9a-f]{2})/\1[0-9a-f]\.json")
HEX_DIGEST = re.compile(r"[0-9a-f]{64}")
CONTENT_TYPES = {".json": "application/json", ".parquet": "application/vnd.apache.parquet"}


class PublishError(Exception):
    """A publish failure with a message safe to display."""


@dataclass(frozen=True, repr=False)
class Credentials:
    account_id: str
    access_key: str
    secret_key: str
    bucket: str


def load_credentials(
    dotenv: Path,
    *,
    env_keys: tuple[str, str, str, str] = ENV_KEYS,
    env_aliases: Mapping[str, str] | None = None,
) -> Credentials:
    """Read only the requested R2 variables, with environment values taking precedence."""
    aliases = env_aliases or {}
    values = {
        key: os.environ.get(key, "").strip() or os.environ.get(aliases.get(key, ""), "").strip()
        for key in env_keys
    }
    missing = {key for key, value in values.items() if not value}
    if missing:
        try:
            lines = dotenv.read_text(encoding="utf-8-sig").splitlines()
        except FileNotFoundError:
            lines = []
        except (OSError, ValueError):
            raise PublishError("Cannot read the R2 environment file.") from None
        for line in lines:
            key, sep, value = line.strip().removeprefix("export ").partition("=")
            key, value = key.strip(), value.strip()
            target = (
                key
                if key in missing
                else next((primary for primary in missing if aliases.get(primary) == key), None)
            )
            if sep and target:
                if len(value) >= 2 and value[0] in "\"'" and value[0] == value[-1]:
                    value = value[1:-1]
                values[target] = value
    if not all(values.values()):
        raise PublishError(f"Set {', '.join(env_keys)}.")
    for key in (env_keys[0], env_keys[3]):
        if not re.fullmatch(r"[a-z0-9-]+", values[key]):
            raise PublishError(
                "R2 account ID and bucket must contain lowercase letters, digits or hyphens."
            )
    if not re.fullmatch(r"[A-Za-z0-9_-]+", values[env_keys[1]]):
        raise PublishError("Invalid R2 access key format.")
    return Credentials(*(values[key] for key in env_keys))


def utc_now() -> datetime:
    return datetime.now(UTC)


def sign_headers(
    method: str,
    url: str,
    body: bytes,
    access_key: str,
    secret_key: str,
    now: datetime,
    *,
    headers: Mapping[str, str] | None = None,
    region: str = "auto",
) -> dict[str, str]:
    """Sign an already URI-encoded S3 path and optional query string."""
    parts = urlsplit(url)
    if parts.fragment:
        raise ValueError("Signed S3 URLs must have no fragment.")
    stamp = now.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    day = stamp[:8]
    payload_hash = sha256(body).hexdigest()
    signed = {name.lower(): " ".join(value.split()) for name, value in (headers or {}).items()}
    signed.update(host=parts.netloc)
    signed["x-amz-date"] = stamp
    signed["x-amz-content-sha256"] = payload_hash
    names = sorted(signed)
    canonical_headers = "".join(f"{name}:{signed[name]}\n" for name in names)
    signed_names = ";".join(names)
    encoded_query = sorted(
        (quote(name, safe="-_.~"), quote(value, safe="-_.~"))
        for name, value in parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True)
    )
    query = "&".join(f"{name}={value}" for name, value in encoded_query)
    canonical = "\n".join(
        (method, parts.path or "/", query, canonical_headers, signed_names, payload_hash)
    )
    scope = f"{day}/{region}/s3/aws4_request"
    to_sign = "\n".join(("AWS4-HMAC-SHA256", stamp, scope, sha256(canonical.encode()).hexdigest()))
    key = ("AWS4" + secret_key).encode()
    for component in (day, region, "s3", "aws4_request"):
        key = hmac.digest(key, component.encode(), "sha256")
    signature = hmac.digest(key, to_sign.encode(), "sha256").hex()
    signed["authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
        f"SignedHeaders={signed_names}, Signature={signature}"
    )
    return signed


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


SHORT_TTL_NAMES = frozenset(
    {MANIFEST_KEY, "index.json", "evidence_core.json", "evidence_heatmap.json"}
)


def _is_pointer(key: str, *, aggregate: bool = False) -> bool:
    """Files that name other objects: uploaded after them and cached for less time."""
    name = key.rsplit("/", 1)[-1]
    if name in SHORT_TTL_NAMES or name.endswith("_summary.json"):
        return True
    return aggregate and (
        key == "region.json"
        or name
        in {
            "authors_index.json",
            "authors_search.json",
            "institutions_index.json",
            "evidence_manifest.json",
            "evidence_core.json",
            "shared_works.json",
        }
    )


class R2Client:
    def __init__(
        self,
        credentials: Credentials,
        prefix: str,
        *,
        clock: Callable[[], datetime] = utc_now,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        prefix = prefix.strip("/")
        if prefix and any(part in {"", ".", ".."} for part in prefix.split("/")):
            raise PublishError("Invalid R2 object prefix.")
        path = f"{credentials.bucket}/{prefix}/" if prefix else f"{credentials.bucket}/"
        self._prefix = f"{prefix}/" if prefix else ""
        self._bucket_url = (
            f"https://{credentials.account_id}.r2.cloudflarestorage.com/"
            f"{quote(credentials.bucket + '/', safe='/')}"
        )
        self._base_url = (
            f"https://{credentials.account_id}.r2.cloudflarestorage.com/{quote(path, safe='/')}"
        )
        self.target_id = sha256(self._base_url.encode()).hexdigest()
        self._credentials = credentials
        self._clock = clock
        self._sleep = sleep
        self._open = build_opener(_NoRedirect()).open

    def _request(
        self,
        method: str,
        key: str,
        body: bytes = b"",
        *,
        before_put: Callable[[], None] | None = None,
        before_request: Callable[[], None] | None = None,
        extra_headers: Mapping[str, str] | None = None,
        query: Mapping[str, str] | None = None,
        bucket_listing: bool = False,
    ) -> bytes | dict[str, str] | None:
        query_string = ""
        if query:
            query_string = "&".join(
                f"{quote(name, safe='-_.~')}={quote(value, safe='-_.~')}"
                for name, value in sorted(query.items())
            )
        url = (self._bucket_url if bucket_listing else self._base_url) + quote(key, safe="/")
        if query_string:
            url += "?" + query_string
        headers = {}
        if method == "PUT":
            # Pointer files that name other objects expire sooner than the objects they point to.
            ttl = 300 if key.rsplit("/", 1)[-1] in SHORT_TTL_NAMES else 3600
            headers = {
                "content-type": CONTENT_TYPES.get(Path(key).suffix, "application/octet-stream"),
                "cache-control": f"public, max-age={ttl}",
            }
            headers.update(extra_headers or {})
        for attempt in range(4):
            signed = sign_headers(
                method,
                url,
                body,
                self._credentials.access_key,
                self._credentials.secret_key,
                self._clock(),
                headers=headers,
            )
            request = Request(url, body if method == "PUT" else None, signed, method=method)  # noqa: S310 - R2 endpoint is fixed HTTPS
            request.add_header("User-Agent", "Plastiverse-Atlas-R2/1.0")
            charge = before_request or before_put
            if charge is not None:
                charge()
            try:
                with self._open(request, timeout=60) as response:
                    if method == "GET":
                        return response.read()
                    if method == "HEAD":
                        return {name.lower(): value for name, value in response.headers.items()}
                    return b""
            except HTTPError as exc:
                status = exc.code
                exc.close()
                if method in {"GET", "HEAD"} and status == 404:
                    return None
                if method == "DELETE" and status == 404:
                    return b""
                if attempt == 3 or (status != 429 and not 500 <= status <= 599):
                    raise PublishError(f"R2 {method} failed with HTTP {status}.") from None
            except (OSError, HTTPException):
                # A dropped connection is retried like a 5xx: a PUT of the same key and bytes
                # is idempotent, so a repeat cannot corrupt the object.
                if attempt == 3:
                    raise PublishError(f"R2 {method} failed during transport.") from None
            self._sleep(2**attempt)
        raise AssertionError("request retry loop exhausted")

    def get_manifest(self) -> bytes | None:
        return self._request("GET", MANIFEST_KEY)

    def get(self, key: str) -> bytes | None:
        """Fetch an object by key; missing objects return None."""
        return self._request("GET", key)

    def head(self, key: str) -> dict[str, str] | None:
        """Read object metadata by key; missing objects return None."""
        result = self._request("HEAD", key)
        return result if isinstance(result, dict) else None

    def put(
        self,
        key: str,
        body: bytes,
        before_put: Callable[[], None],
        *,
        metadata: Mapping[str, str] | None = None,
    ) -> None:
        extra = {f"x-amz-meta-{name.lower()}": value for name, value in (metadata or {}).items()}
        self._request("PUT", key, body, before_put=before_put, extra_headers=extra)

    def list_keys(
        self, prefix: str, before_request: Callable[[], None]
    ) -> list[tuple[str, datetime]]:
        return [
            (key, modified) for key, modified, _ in self.list_keys_exact(prefix, before_request)
        ]

    def list_keys_exact(
        self, prefix: str, before_request: Callable[[], None]
    ) -> list[tuple[str, datetime, str]]:
        """List objects beneath a client-relative prefix using S3 ListObjectsV2."""
        if prefix.startswith("/") or any(part in {".", ".."} for part in prefix.split("/")):
            raise PublishError("Invalid R2 listing prefix.")
        results: list[tuple[str, datetime, str]] = []
        token: str | None = None
        seen_tokens: set[str] = set()
        seen_keys: set[str] = set()
        pages = 0
        namespace = "http://s3.amazonaws.com/doc/2006-03-01/"
        while True:
            pages += 1
            if pages > 1000:
                raise PublishError("R2 listing exceeded the 1,000-page limit.")
            if token is not None:
                if token in seen_tokens:
                    raise PublishError("R2 listing repeated a continuation token.")
                seen_tokens.add(token)
            query = {"list-type": "2", "prefix": self._prefix + prefix}
            if token is not None:
                query["continuation-token"] = token
            raw = self._request(
                "GET",
                "",
                before_request=before_request,
                query=query,
                bucket_listing=True,
            )
            if not isinstance(raw, bytes):
                raise PublishError("R2 listing returned no response body.")
            try:
                root = ElementTree.fromstring(raw)
                if root.tag != f"{{{namespace}}}ListBucketResult":
                    raise ValueError
                contents = root.findall(f"{{{namespace}}}Contents")
                key_counts = root.findall(f"{{{namespace}}}KeyCount")
                truncated_values = root.findall(f"{{{namespace}}}IsTruncated")
                next_tokens = root.findall(f"{{{namespace}}}NextContinuationToken")
                if len(key_counts) != 1 or len(truncated_values) != 1 or len(next_tokens) > 1:
                    raise ValueError
                if int(key_counts[0].text or "") != len(contents):
                    raise ValueError
                page_results = []
                for item in contents:
                    key = item.findtext(f"{{{namespace}}}Key")
                    modified = item.findtext(f"{{{namespace}}}LastModified")
                    if not key or modified is None or not key.startswith(self._prefix):
                        raise ValueError
                    relative = key[len(self._prefix) :]
                    if not relative.startswith(prefix):
                        raise ValueError
                    timestamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
                    if timestamp.tzinfo is None:
                        raise ValueError
                    if relative in seen_keys or any(
                        existing == relative for existing, _, _ in page_results
                    ):
                        raise ValueError
                    page_results.append((relative, timestamp.astimezone(UTC), modified))
                truncated = truncated_values[0].text
                next_token = next_tokens[0].text if next_tokens else None
                if truncated == "true":
                    if not next_token:
                        raise ValueError
                    if next_token in seen_tokens:
                        raise ValueError
                    seen_keys.update(key for key, _, _ in page_results)
                    results.extend(page_results)
                    token = next_token
                    continue
                if truncated != "false":
                    raise ValueError
                if next_token:
                    raise ValueError
                seen_keys.update(key for key, _, _ in page_results)
                results.extend(page_results)
            except (ElementTree.ParseError, ValueError, TypeError):
                raise PublishError("Invalid R2 ListObjectsV2 response.") from None
            return results

    def delete(self, key: str, before_request: Callable[[], None]) -> None:
        """Delete an object; an already absent key is considered retired."""
        self._request("DELETE", key, before_request=before_request)


@dataclass(frozen=True)
class ObjectInfo:
    sha256: str
    bytes: int


class ObjectManifest(Protocol):
    @property
    def body(self) -> bytes: ...

    @property
    def objects(self) -> Mapping[str, ObjectInfo]: ...

    @property
    def fingerprint(self) -> str: ...


@dataclass(frozen=True)
class Manifest:
    body: bytes
    shard_count: int
    author_count: int
    objects: dict[str, ObjectInfo]

    @property
    def fingerprint(self) -> str:
        """Stable identifier for the manifest contents, excluding its build timestamp."""
        objects = [(key, item.sha256, item.bytes) for key, item in sorted(self.objects.items())]
        content = json.dumps([self.shard_count, self.author_count, objects]).encode()
        return sha256(content).hexdigest()


def _valid_object_key(key: str) -> bool:
    if AUTHOR_KEY.fullmatch(key):
        return True
    if not key.startswith("search/") or not key.endswith(".json"):
        return False
    prefix = key[len("search/") : -len(".json")]
    return prefix == "_" or (1 <= len(prefix) <= 2 and prefix.isalpha())


def parse_manifest(raw: bytes) -> Manifest:
    try:
        data = json.loads(raw)
        if data["schema"] != MANIFEST_SCHEMA or not isinstance(data["generated_at"], str):
            raise ValueError
        shard_count, author_count = data["shard_count"], data["author_count"]
        if type(shard_count) is not int or not 1 <= shard_count <= 4096:
            raise ValueError
        if type(author_count) is not int or author_count < 0:
            raise ValueError
        objects = {}
        for key, info in data["objects"].items():
            if (
                not _valid_object_key(key)
                or not HEX_DIGEST.fullmatch(info["sha256"])
                or type(info["bytes"]) is not int
                or info["bytes"] < 1
            ):
                raise ValueError
            objects[key] = ObjectInfo(info["sha256"], info["bytes"])
        expected = {f"authors/{index >> 4:02x}/{index:03x}.json" for index in range(shard_count)}
        if {key for key in objects if key.startswith("authors/")} != expected:
            raise ValueError
    except (ValueError, TypeError, AttributeError, KeyError):
        raise PublishError("Invalid GX-3 manifest.") from None
    return Manifest(raw, shard_count, author_count, objects)


@dataclass(frozen=True)
class PublishPlan:
    shards: tuple[str, ...]
    write_count: int
    bytes: int
    already_uploaded: int = 0
    unverified_resume: int = 0


def plan_publish(
    local: ObjectManifest, previous: ObjectManifest | None, *, full_rewrite: bool = False
) -> PublishPlan:
    old = previous.objects if previous else {}
    shards = tuple(
        key
        for key, info in sorted(local.objects.items())
        if full_rewrite or key not in old or info.sha256 != old[key].sha256
    )
    if not shards and previous and local.fingerprint == previous.fingerprint:
        return PublishPlan((), 0, 0)
    return PublishPlan(
        shards, len(shards) + 1, sum(local.objects[k].bytes for k in shards) + len(local.body)
    )


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        # On Windows a reader that has the target open (for example a progress check of the
        # write counter) makes replace() fail briefly with PermissionError; retry a few times.
        for attempt in range(6):
            try:
                temporary.replace(path)
                break
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.05 * 2**attempt)
    finally:
        temporary.unlink(missing_ok=True)


def _journal_path(counter: Path, target_id: str) -> Path:
    """Return a filesystem-safe journal path scoped to one R2 bucket prefix."""
    safe_id = sha256(target_id.encode("utf-8")).hexdigest()
    return counter.parent / "r2_journal" / f"{safe_id}.json"


def _read_journal(path: Path, fingerprint: str) -> tuple[dict[str, str], bool]:
    """Read matching journal hashes; the boolean reports a stale target digest."""
    try:
        raw = json.loads(path.read_bytes())
    except FileNotFoundError:
        return {}, False
    except (OSError, ValueError, UnicodeError):
        return {}, True
    if not isinstance(raw, dict) or not isinstance(raw.get("objects"), dict):
        return {}, True
    if raw.get("fingerprint") != fingerprint:
        return {}, True
    objects = raw["objects"]
    if any(
        not isinstance(key, str) or not isinstance(value, str) or not HEX_DIGEST.fullmatch(value)
        for key, value in objects.items()
    ):
        return {}, True
    return objects, False


def _write_journal(path: Path, fingerprint: str, objects: Mapping[str, str]) -> None:
    body = (
        json.dumps(
            {"fingerprint": fingerprint, "objects": dict(sorted(objects.items()))},
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        + b"\n"
    )
    _atomic_write(path, body)


@contextmanager
def _publish_lock(counter: Path) -> Iterator[None]:
    counter.parent.mkdir(parents=True, exist_ok=True)
    lock = counter.with_name(counter.name + ".lock")
    with lock.open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise PublishError("Another publisher holds the local write-counter lock.") from None
        yield  # Closing the handle releases the lock on either platform.


class WriteBudget:
    def __init__(
        self,
        path: Path,
        ceiling: int,
        max_writes: int | None,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.path = path
        self.ceiling = ceiling
        self.max_writes = max_writes
        self.clock = clock
        self.attempts = 0
        self._counts = self._read()

    def _read(self) -> dict[str, int]:
        try:
            counts = json.loads(self.path.read_bytes())
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            raise PublishError("Cannot read the R2 write counter.") from None
        if not isinstance(counts, dict) or any(
            not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month)
            or type(count) is not int
            or count < 0
            for month, count in counts.items()
        ):
            raise PublishError("Invalid R2 write counter.")
        return counts

    def _month(self) -> str:
        return self.clock().astimezone(UTC).strftime("%Y-%m")

    def _check(self, month: str, writes: int) -> None:
        if self._counts.get(month, 0) + writes > self.ceiling:
            raise PublishError(f"Monthly R2 write ceiling ({self.ceiling:,}) would be exceeded.")
        if self.max_writes is not None and self.attempts + writes > self.max_writes:
            raise PublishError(f"Per-run R2 write limit ({self.max_writes:,}) would be exceeded.")

    def preflight(self, writes: int) -> None:
        if writes:
            self._check(self._month(), writes)

    def reserve_attempt(self) -> None:
        """Charge before each PUT, including retries and requests with unknown outcomes."""
        month = self._month()
        self._check(month, 1)
        self._counts[month] = self._counts.get(month, 0) + 1
        _atomic_write(self.path, (json.dumps(self._counts, sort_keys=True) + "\n").encode())
        self.attempts += 1


@dataclass(frozen=True)
class PublishTarget:
    folder: Path
    manifest: ObjectManifest
    parse_previous: Callable[[bytes], ObjectManifest]
    client: R2Client | None = None
    previous_path: Path | None = None
    aggregate: bool = False

    def prepare(
        self, counter: Path, full_rewrite: bool, *, apply: bool = False, workers: int = 1
    ) -> tuple[PublishPlan, Path | None, str, Path | None, dict[str, str], bool]:
        fingerprint = self.manifest.fingerprint
        pending = None
        journal = None
        uploaded: dict[str, str] = {}
        stale_journal = False
        if self.client is not None:
            pending = counter.with_name(f"{counter.name}.{self.client.target_id}.pending")
            journal = _journal_path(counter, self.client.target_id)
            uploaded, stale_journal = _read_journal(journal, fingerprint)
            try:
                saved = pending.read_text(encoding="ascii")
            except FileNotFoundError:
                saved = ""
            if saved:
                previous_fingerprint, _, mode = saved.partition(":")
                if previous_fingerprint != fingerprint and not full_rewrite:
                    raise PublishError(
                        "An incomplete publish targets another build. Use --full-rewrite."
                    )
                full_rewrite = full_rewrite or mode == "rewrite"
        if self.previous_path is not None:
            baseline = self.previous_path.read_bytes()
        else:
            baseline = self.client.get_manifest() if self.client else None
        previous = self.parse_previous(baseline) if baseline is not None else None
        plan = plan_publish(self.manifest, previous, full_rewrite=full_rewrite)
        candidates = tuple(
            key for key in plan.shards if uploaded.get(key) == self.manifest.objects[key].sha256
        )
        if apply and candidates:
            assert self.client is not None  # noqa: S101 - apply requires a client

            def is_present(key: str) -> tuple[str, bool]:
                info = self.manifest.objects[key]
                headers = self.client.head(key)
                valid = headers is not None and (
                    headers.get("x-amz-meta-sha256") == info.sha256
                    and headers.get("content-length") == str(info.bytes)
                )
                return key, valid

            if workers == 1:
                checked = map(is_present, candidates)
                resumed = tuple(key for key, valid in checked if valid)
            else:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    checked = pool.map(is_present, candidates)
                    resumed = tuple(key for key, valid in checked if valid)
        else:
            resumed = candidates
        unverified = len(candidates) if not apply else 0
        if resumed:
            skipped = set(resumed)
            remaining = tuple(key for key in plan.shards if key not in skipped)
            plan = PublishPlan(
                remaining,
                len(remaining) + 1 if plan.write_count else 0,
                sum(self.manifest.objects[key].bytes for key in remaining)
                + (len(self.manifest.body) if plan.write_count else 0),
                len(resumed) if apply else 0,
                unverified,
            )
        elif unverified:
            plan = PublishPlan(plan.shards, plan.write_count, plan.bytes, 0, unverified)
        # A partial run may overwrite objects before advancing the manifest. Pin the attempted
        # build and any full-rewrite mode until all writes succeed.
        marker = fingerprint + (":rewrite" if full_rewrite else "")
        return plan, pending, marker, journal, uploaded, stale_journal


def publish_many(
    targets: Sequence[PublishTarget],
    counter: Path,
    *,
    apply: bool = False,
    full_rewrite: bool = False,
    ceiling: int = DEFAULT_CEILING,
    max_writes: int | None = None,
    report: Callable[[PublishTarget, PublishPlan], None] = lambda target, plan: None,
    clock: Callable[[], datetime] = utc_now,
    workers: int = 1,
    after_publish: Callable[[WriteBudget], None] | None = None,
) -> tuple[PublishPlan, ...]:
    """Preflight every target before any PUT and charge attempts to one shared counter.

    ``workers`` > 1 uploads a target's shards in parallel threads (the counter is charged under a
    lock); the manifest is still written last, only after every shard succeeded.
    """
    if workers < 1:
        raise ValueError("workers must be at least 1")
    if apply and any(target.client is None for target in targets):
        raise PublishError("R2 credentials are required for upload.")
    with _publish_lock(counter) if apply or after_publish is not None else nullcontext():
        ready = [
            target.prepare(counter, full_rewrite, apply=apply, workers=workers)
            for target in targets
        ]
        for target, (plan, _, _, _, _, _) in zip(targets, ready, strict=True):
            report(target, plan)
        budget = WriteBudget(counter, ceiling, max_writes, clock)
        # Remote retirement includes LIST charges and needs one combined preflight after planning.
        if apply or after_publish is None:
            budget.preflight(sum(plan.write_count for plan, _, _, _, _, _ in ready))
        if apply:
            for target, (plan, pending, marker, journal, uploaded, stale_journal) in zip(
                targets, ready, strict=True
            ):
                client = target.client
                assert client is not None and pending is not None  # noqa: S101 - apply prepares both
                if journal is not None and stale_journal:
                    journal.unlink(missing_ok=True)
                if plan.write_count:
                    budget.preflight(plan.write_count)
                    _atomic_write(pending, marker.encode("ascii"))
                    lock = threading.Lock()

                    def charge(lock: threading.Lock = lock) -> None:
                        with lock:
                            budget.reserve_attempt()

                    def put_shard(key: str, target: PublishTarget = target) -> tuple[str, str]:
                        body = (target.folder / key).read_bytes()
                        info = target.manifest.objects[key]
                        if len(body) != info.bytes or sha256(body).hexdigest() != info.sha256:
                            raise PublishError(
                                "A local shard differs from the manifest. Rebuild the shards."
                            )
                        target.client.put(  # type: ignore[union-attr]
                            key, body, charge, metadata={"sha256": info.sha256}
                        )
                        return key, info.sha256

                    # Pointer files (summaries, the evidence core) go up only after every object
                    # they name, so a reader never meets a pointer whose targets are missing.
                    pointers = [
                        key for key in plan.shards if _is_pointer(key, aggregate=target.aggregate)
                    ]
                    for batch in (
                        [k for k in plan.shards if not _is_pointer(k, aggregate=target.aggregate)],
                        pointers,
                    ):
                        succeeded = []
                        failure = None
                        if workers == 1:
                            for key in batch:
                                try:
                                    succeeded.append(put_shard(key))
                                except BaseException as exc:
                                    failure = exc
                                    break
                        else:
                            from concurrent.futures import as_completed

                            with ThreadPoolExecutor(max_workers=workers) as pool:
                                futures = [pool.submit(put_shard, key) for key in batch]
                                for future in as_completed(futures):
                                    try:
                                        succeeded.append(future.result())
                                    except BaseException as exc:
                                        if failure is None:
                                            failure = exc
                        uploaded.update(succeeded)
                        if journal is not None and succeeded:
                            _write_journal(journal, target.manifest.fingerprint, uploaded)
                        if failure is not None:
                            raise failure
                    client.put(MANIFEST_KEY, target.manifest.body, budget.reserve_attempt)
                    if journal is not None:
                        journal.unlink(missing_ok=True)
                elif journal is not None:
                    # The current remote manifest already proves this target was promoted.
                    journal.unlink(missing_ok=True)
                pending.unlink(missing_ok=True)
        if after_publish is not None:
            after_publish(budget)
        return tuple(plan for plan, _, _, _, _, _ in ready)


def publish(
    folder: Path,
    counter: Path,
    *,
    client: R2Client | None = None,
    previous_path: Path | None = None,
    apply: bool = False,
    full_rewrite: bool = False,
    ceiling: int = DEFAULT_CEILING,
    max_writes: int | None = None,
    report: Callable[[PublishPlan], None] = lambda plan: None,
    clock: Callable[[], datetime] = utc_now,
) -> PublishPlan:
    if client is None and (apply or previous_path is None):
        raise PublishError("R2 credentials are required for remote comparison or upload.")
    local = parse_manifest((folder / MANIFEST_KEY).read_bytes())
    (plan,) = publish_many(
        [PublishTarget(folder, local, parse_manifest, client, previous_path)],
        counter,
        apply=apply,
        full_rewrite=full_rewrite,
        ceiling=ceiling,
        max_writes=max_writes,
        report=lambda target, plan: report(plan),
        clock=clock,
    )
    return plan
