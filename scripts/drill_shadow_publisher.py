"""Run a small, isolated live drill of the shadow publisher."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.publish.r2 import ObjectInfo, R2Client, load_credentials  # noqa: E402
from atlas.publish.region_r2 import _manifest  # noqa: E402
from atlas.publish.shadow import (  # noqa: E402
    STORAGE_LIMIT,
    Scope,
    ShadowPublisher,
    validate_namespace,
)

PREFIX = "global-refresh/shadow/"
PUT_CAP = 200


class CountingClient:
    """Count requests and enforce an isolated, bounded write set."""

    def __init__(self, client: Any, namespace: str, *, fail_after: int | None = None):
        self.client = client
        self.prefix = PREFIX + namespace + "/"
        self.fail_after = fail_after
        self.counts = {name: 0 for name in ("PUT", "GET", "HEAD", "DELETE")}
        self.created: set[str] = set()

    def _request(self, method, key, body=b"", **kwargs):
        if method not in self.counts:
            raise AssertionError(f"unexpected operation {method}")
        if method in {"PUT", "DELETE"} and not key.startswith(self.prefix):
            raise AssertionError(f"write outside drill namespace: {key}")
        self.counts[method] += 1
        if method == "PUT" and sum(self.counts[x] for x in ("PUT", "DELETE")) > PUT_CAP:
            raise AssertionError("drill PUT cap exceeded")
        prior = self.client._request
        if method == "PUT" and self.fail_after is not None and "/objects/" in key:
            object_puts = sum(1 for item in self.created if "/objects/" in item)
            if object_puts >= self.fail_after:
                self.fail_after = None
                raise OSError("deliberate interruption after five object PUTs")
        result = prior(method, key, body, **kwargs)
        if method == "PUT":
            self.created.add(key)
        return result

    def list_keys(self, prefix, before_request):
        return self.client.list_keys(prefix, before_request)

    def delete(self, key, before_request=None):
        if not key.startswith(self.prefix):
            raise AssertionError(f"delete outside drill namespace: {key}")
        self.counts["DELETE"] += 1
        self.client.delete(key, before_request or (lambda: None))


def _fixture(root: Path, variant: str) -> list[Scope]:
    result = []
    for scope_name in ("made-up-north", "made-up-south"):
        folder = root / variant / scope_name
        folder.mkdir(parents=True, exist_ok=True)
        objects = {}
        for index in range(6):
            key = f"notes/item-{index}.txt"
            base_variant = "A" if variant in {"A", "B"} else variant
            body = f"Fictional {scope_name} {base_variant} note {index}.\n".encode()
            if variant == "B" and (
                (scope_name == "made-up-north" and index == 1)
                or (scope_name == "made-up-south" and index == 4)
            ):
                body = f"Changed fictional {scope_name} B note {index}.\n".encode()
            target = folder / key
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            objects[key] = ObjectInfo(hashlib.sha256(body).hexdigest(), len(body))
        result.append(Scope(scope_name, folder, _manifest(scope_name, objects)))
    return result


def _publisher(client, namespace, scopes, *, run, attempt, variant, max_writes=None):
    return ShadowPublisher(
        client,
        namespace,
        scopes,
        run_id=run,
        run_attempt=attempt,
        revision_id=variant,
        input_digest=hashlib.sha256(variant.encode()).hexdigest(),
        max_writes=max_writes,
        workers=1,
    )


def _reads_back(client: CountingClient, scopes: list[Scope]) -> bool:
    """Read every object of a release and compare its checksum."""
    for scope in scopes:
        for info in scope.manifest.objects.values():
            key = f"{client.prefix}regions/{scope.name}/objects/{info.sha256}"
            body = client._request("GET", key)
            if body is None or hashlib.sha256(body).hexdigest() != info.sha256:
                return False
    return True


def _cleanup(raw: Any, counted: CountingClient) -> str:
    if getattr(raw, "delete", None) is None:
        return "client has no delete method; keys left"
    for key in sorted(counted.created):
        counted.delete(key)
    return (
        "failed: keys remain"
        if raw.list_keys(counted.prefix, lambda: None)
        else "deleted and confirmed"
    )


def run_drill(*, client, namespace: str, apply: bool, keep: bool = False) -> dict[str, Any]:
    validate_namespace(namespace)
    raw = client.client if isinstance(client, CountingClient) else client
    existing = raw.list_keys(PREFIX + namespace + "/", lambda: None)
    if existing:
        raise RuntimeError("Refusing drill: namespace already contains keys")
    counted = client if isinstance(client, CountingClient) else CountingClient(client, namespace)
    cases = {str(number): "not_supported" for number in (4, 3, 7, 8, 9)}
    details: dict[str, Any] = {}
    with TemporaryDirectory(prefix="shadow-drill-") as temporary:
        root = Path(temporary)
        a = _fixture(root, "A")
        b = _fixture(root, "B")
        if not apply:
            plan = _publisher(counted, namespace, a, run="plan", attempt=1, variant="A").run(
                apply=False
            )
            details["plan"] = plan
            details["status"] = "planned"
        else:
            # Interrupt after five object PUTs; the serial fixture makes the boundary exact.
            counted.fail_after = 5
            p1 = _publisher(counted, namespace, a, run="drill-a", attempt=1, variant="A")
            try:
                p1.run(apply=True)
            except OSError:
                pass
            ledger = json.loads(counted._request("GET", counted.prefix + "ledger.json"))
            first = ledger["runs"][-1]
            absent = counted._request("GET", counted.prefix + "HEAD") is None
            cases["4"] = (
                "passed"
                if first["status"] == "failed" and len(first["verified_keys"]) == 5 and absent
                else "failed"
            )
            p2 = _publisher(counted, namespace, a, run="drill-a", attempt=2, variant="A")
            retry = p2.run(apply=True)
            attempts = json.loads(counted._request("GET", counted.prefix + "ledger.json"))["runs"]
            second_puts = retry["puts"]["objects"]
            cases["4"] = (
                "passed"
                if cases["4"] == "passed" and second_puts == 7 and len(attempts) >= 2
                else "failed"
            )
            cases["3"] = "passed" if retry["status"] == "verified" else "failed"
            changed = _publisher(counted, namespace, b, run="drill-b", attempt=1, variant="B").run(
                apply=True
            )
            cases["3"] = "passed" if changed["puts"]["objects"] == 2 else "failed"
            rollback = p2.rollback()
            head = json.loads(counted._request("GET", counted.prefix + "HEAD"))
            cases["7"] = (
                "passed"
                if rollback["status"] == "verified"
                and head["release_id"] == p2.release_id
                and _reads_back(counted, a)
                else "failed"
            )
            repeat = _publisher(
                counted, namespace, b, run="drill-b-repeat", attempt=1, variant="B"
            ).run(apply=True)
            cases["7"] = (
                "passed" if cases["7"] == "passed" and repeat["puts"]["objects"] == 0 else "failed"
            )
            for label, kwargs in (("writes", {"max_writes": 1}), ("class_b", {}), ("storage", {})):
                if label == "class_b":
                    import atlas.publish.shadow as shadow_module

                    original = shadow_module.CLASS_B_LIMIT
                    shadow_module.CLASS_B_LIMIT = 1
                elif label == "storage":
                    current = counted._request("GET", counted.prefix + "ledger.json")
                    ledger_value = json.loads(current)
                    ledger_value["storage_bytes"] = STORAGE_LIMIT
                    counted._request(
                        "PUT",
                        counted.prefix + "ledger.json",
                        json.dumps(ledger_value, sort_keys=True, separators=(",", ":")).encode()
                        + b"\n",
                        extra_headers={
                            "If-Match": counted._request("HEAD", counted.prefix + "ledger.json")[
                                "etag"
                            ]
                        },
                    )
                before_puts = counted.counts["PUT"]
                try:
                    quota = _publisher(
                        counted,
                        namespace,
                        _fixture(root, "C"),
                        run=f"quota-{label}",
                        attempt=1,
                        variant=f"C-{label}",
                        **kwargs,
                    ).run(apply=True)
                finally:
                    if label == "class_b":
                        shadow_module.CLASS_B_LIMIT = original
                details[f"quota_{label}"] = quota
                if quota["status"] != "quota_stop" or counted.counts["PUT"] != before_puts:
                    cases["8"] = "failed"
                elif cases["8"] != "failed":
                    cases["8"] = "passed"
            ledger = json.loads(counted._request("GET", counted.prefix + "ledger.json"))
            replacement_run = next(row for row in ledger["runs"] if row["run_id"] == "drill-b")
            cases["9"] = "not_supported"
            details.update(
                {
                    "release_a": p2.release_id,
                    "release_b": changed["release_id"],
                    "retention_deadline": ledger.get("retention_deadline"),
                    "replacement_run": replacement_run,
                    "changed_object_puts": changed["puts"]["objects"],
                    "rollback": rollback,
                    "repeat": repeat,
                }
            )
    if not keep and apply:
        details["cleanup"] = _cleanup(raw, counted)
        if details["cleanup"].startswith("failed"):
            cases["cleanup"] = "failed"
    details["cases"] = cases
    details["counts"] = counted.counts
    details["created_keys"] = sorted(counted.created)
    return details


def main(argv=None, *, client=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="perform writes against R2")
    parser.add_argument("--keep", action="store_true", help="keep drill keys after completion")
    parser.add_argument("--report-json", type=Path, default=Path("shadow-drill-report.json"))
    parser.add_argument("--namespace", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    namespace = args.namespace or f"test-{int(time.time())}-drill"
    validate_namespace(namespace)
    if not args.apply:
        print(f"Shadow drill plan: namespace={namespace}; pass --apply to write.")
        report = {
            "status": "planned",
            "namespace": namespace,
            "cases": {},
            "counts": {"PUT": 0, "GET": 0, "HEAD": 0, "DELETE": 0},
        }
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return 0
    if client is None:
        client = R2Client(load_credentials(ROOT / ".env"), "")
    counted = CountingClient(client, namespace)
    try:
        report = run_drill(client=counted, namespace=namespace, apply=True, keep=args.keep)
    except Exception:
        # A crashed drill must not leave keys behind; its namespace is printed for a manual check.
        if not args.keep:
            print(f"drill crashed in {namespace}; cleanup: {_cleanup(client, counted)}")
        raise
    for case, status in report["cases"].items():
        print(f"case {case}: {status}")
    print("totals: " + " ".join(f"{key}={value}" for key, value in report["counts"].items()))
    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return int(any(status == "failed" for status in report["cases"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
