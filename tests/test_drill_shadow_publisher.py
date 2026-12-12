from __future__ import annotations

import hashlib

import pytest

from atlas.publish.r2 import PublishError
from scripts.drill_shadow_publisher import PUT_CAP, CountingClient, main, run_drill


class MemoryR2:
    def __init__(self):
        self.values = {}
        self.etags = {}

    def list_keys(self, prefix, before_request):
        return sorted(key for key in self.values if key.startswith(prefix))

    def _request(
        self, method, key, body=b"", *, before_put=None, before_request=None, extra_headers=None
    ):
        headers = extra_headers or {}
        if method in {"GET", "HEAD"}:
            if before_request:
                before_request()
            if method == "GET":
                return self.values.get(key)
            return {"etag": self.etags[key]} if key in self.values else None
        if method == "PUT":
            if headers.get("If-None-Match") == "*" and key in self.values:
                raise PublishError("HTTP 412")
            if headers.get("If-Match") and self.etags.get(key) != headers["If-Match"]:
                raise PublishError("HTTP 412")
            if before_put:
                before_put()
            self.values[key] = body
            self.etags[key] = hashlib.md5(body, usedforsecurity=False).hexdigest()
            return b""
        raise AssertionError(method)

    def delete(self, key, before_request):
        before_request()
        self.values.pop(key, None)
        self.etags.pop(key, None)


def test_live_drill_cases_pass_and_cleanup(tmp_path):
    client = MemoryR2()
    report = run_drill(client=client, namespace="test-1234-drill", apply=True)
    assert report["cases"] == {
        "4": "passed",
        "3": "passed",
        "7": "passed",
        "8": "passed",
        "9": "not_supported",
    }
    assert report["cleanup"] == "deleted and confirmed"
    assert not client.values
    assert report["counts"]["PUT"] < PUT_CAP


def test_counting_client_stops_put_cap():
    client = MemoryR2()
    wrapper = CountingClient(client, "test-1234-drill")
    for index in range(PUT_CAP):
        wrapper._request("PUT", wrapper.prefix + f"k-{index}", b"x")
    with pytest.raises(AssertionError, match="PUT cap"):
        wrapper._request("PUT", wrapper.prefix + "over-cap", b"x")


def test_counting_client_rejects_outside_namespace():
    wrapper = CountingClient(MemoryR2(), "test-1234-drill")
    with pytest.raises(AssertionError, match="outside drill namespace"):
        wrapper._request("PUT", "global-refresh/shadow/other/key", b"x")


def test_no_apply_prints_plan_without_writes(tmp_path, capsys):
    client = MemoryR2()
    assert main(["--report-json", str(tmp_path / "report.json")], client=client) == 0
    assert not client.values
    assert "pass --apply" in capsys.readouterr().out
