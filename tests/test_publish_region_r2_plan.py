import io
import json
from hashlib import sha256
from urllib.error import HTTPError

import pytest

from atlas.publish import region_r2
from scripts import publish_region_r2


def manifest(slug, objects):
    return region_r2._manifest(slug, objects)


def response(body, headers=None):
    return _Response(body, headers or {})


class _Response:
    def __init__(self, body, headers):
        self.body = body
        self.headers = headers

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self):
        return self.body


def test_capture_writes_valid_manifest_digest_and_cache_metadata(tmp_path):
    slug = "sample-region"
    body = manifest(slug, {"index.json": region_r2.ObjectInfo(sha256(b"x").hexdigest(), 1)}).body
    calls = []

    def getter(url, *, timeout):
        calls.append((url, timeout))
        return response(body, {"Cache-Control": "public, max-age=300", "ETag": '"abc"'})

    report = publish_region_r2.capture_previous_manifests([slug], tmp_path, getter=getter)
    path = tmp_path / slug / "manifest.json"
    assert path.read_bytes() == body
    assert report[slug]["sha256"] == sha256(body).hexdigest()
    assert report[slug]["cache_control"] == "public, max-age=300"
    assert json.loads((tmp_path / slug / "capture.json").read_text())["etag"] == '"abc"'
    assert calls == [(publish_region_r2.PUBLIC_MANIFEST.format(slug=slug), 20)]


@pytest.mark.parametrize("body", [b"not json", b'{"schema":"wrong","region":"x","objects":{}}'])
def test_capture_marks_missing_or_malformed_baseline_incomplete(tmp_path, body):
    def getter(_url, *, timeout):
        return response(body)

    result = publish_region_r2.capture_previous_manifests(
        ["sample-region"], tmp_path, getter=getter, retries=1
    )
    assert result["sample-region"]["status"] == "incomplete"
    assert not (tmp_path / "sample-region" / "manifest.json").exists()


def test_capture_retries_bounded_server_errors(tmp_path):
    slug = "sample-region"
    body = manifest(slug, {"index.json": region_r2.ObjectInfo(sha256(b"x").hexdigest(), 1)}).body
    attempts = []

    def getter(_url, *, timeout):
        attempts.append(timeout)
        if len(attempts) == 1:
            raise HTTPError("https://example.invalid", 503, "unavailable", {}, io.BytesIO())
        return response(body)

    result = publish_region_r2.capture_previous_manifests(
        [slug], tmp_path, getter=getter, retries=2
    )
    assert result[slug]["status"] == "captured"
    assert attempts == [20, 20]


def test_plan_counts_exact_bytes_for_noop_changed_and_removal_only(tmp_path):
    base = {
        "index.json": region_r2.ObjectInfo(sha256(b"old").hexdigest(), 3),
        "remove.json": region_r2.ObjectInfo(sha256(b"gone").hexdigest(), 4),
    }
    previous = manifest("sample-region", base)
    same = manifest("sample-region", dict(base))
    from atlas.publish.r2 import plan_publish

    assert plan_publish(same, previous).write_count == 0
    changed = manifest(
        "sample-region", {**base, "index.json": region_r2.ObjectInfo(sha256(b"new").hexdigest(), 3)}
    )
    plan = plan_publish(changed, previous)
    assert plan.shards == ("index.json",)
    assert plan.write_count == 2
    assert plan.bytes == 3 + len(changed.body)
    removed = manifest("sample-region", {"index.json": base["index.json"]})
    plan = plan_publish(removed, previous)
    assert plan.shards == ()
    assert plan.write_count == 1
    assert plan.bytes == len(removed.body)


def test_capture_rejects_invalid_slug_before_get(tmp_path):
    with pytest.raises(Exception, match="Invalid region slug"):
        publish_region_r2.capture_previous_manifests(
            ["../secret"], tmp_path, getter=lambda *_a, **_k: pytest.fail("GET called")
        )


def test_capture_http_404_is_missing_baseline(tmp_path):
    def getter(_url, *, timeout):
        raise HTTPError("https://example.invalid", 404, "missing", {}, io.BytesIO())

    result = publish_region_r2.capture_previous_manifests(
        ["sample-region"], tmp_path, getter=getter
    )
    assert result["sample-region"]["status"] == "incomplete"
    assert result["sample-region"]["error"] == "HTTP 404"


@pytest.mark.parametrize("slug", ["world", "_shared"])
def test_aggregate_capture_http_404_is_empty_baseline(tmp_path, slug):
    def getter(_url, *, timeout):
        raise HTTPError("https://example.invalid", 404, "missing", {}, io.BytesIO())

    result = publish_region_r2.capture_previous_manifests(
        [slug], tmp_path, getter=getter, retries=1
    )
    assert result[slug]["status"] == "captured"
    assert result[slug]["baseline"] == "empty"
    previous = region_r2.parse_manifest((tmp_path / slug / "manifest.json").read_bytes(), slug)
    current = manifest(slug, {"new.json": region_r2.ObjectInfo(sha256(b"x").hexdigest(), 1)})
    from atlas.publish.r2 import plan_publish

    assert plan_publish(current, previous).shards == ("new.json",)


def test_aggregate_capture_http_500_remains_incomplete(tmp_path):
    def getter(_url, *, timeout):
        raise HTTPError("https://example.invalid", 500, "unavailable", {}, io.BytesIO())

    result = publish_region_r2.capture_previous_manifests(
        ["world"], tmp_path, getter=getter, retries=1
    )
    assert result["world"]["status"] == "incomplete"
    assert result["world"]["error"] == "HTTP 500"
