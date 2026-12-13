from __future__ import annotations

import json
import re
from email.message import Message
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from scripts.check_deploy_live import check_once
from scripts.check_lighthouse_limits import validate

ROOT = Path(__file__).resolve().parents[1]


def test_workflows_are_valid_and_actions_are_first_party_or_sha_pinned():
    workflows = list((ROOT / ".github/workflows").glob("*.yml"))
    local_actions = list((ROOT / ".github/actions").glob("*/action.yml"))
    for path in [*workflows, *local_actions]:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        for job in [*data.get("jobs", {}).values(), data.get("runs", {})]:
            for step in job.get("steps", []):
                uses = step.get("uses", "")
                if uses.startswith("./"):  # this repository's own action, checked in this loop
                    assert ROOT / uses / "action.yml" in local_actions, uses
                elif uses:
                    source, _, ref = uses.partition("@")
                    if not source.startswith("actions/"):
                        assert re.fullmatch(r"[0-9a-fA-F]{40}", ref), (
                            f"third-party action must use a full commit SHA: {path}: {uses}"
                        )


def test_deploy_build_blocks_framework_failure_and_runs_post_deploy_check():
    workflow = yaml.load(
        (ROOT / ".github/workflows/build_deploy.yml").read_text(), Loader=yaml.BaseLoader
    )
    build = workflow["jobs"]["build"]
    assert "ATLAS_AGGREGATE_ROUTES" not in str(build)
    framework = next(step for step in build["steps"] if step.get("id") == "framework")
    assert "continue-on-error" not in framework
    check = workflow["jobs"]["live_check"]
    assert check["needs"] == "deploy"
    assert check["timeout-minutes"] == "10"
    assert check["permissions"] == {"contents": "read"}


def test_dependabot_includes_weekly_framework_npm_group_with_three_pr_limit():
    config = yaml.safe_load((ROOT / ".github/dependabot.yml").read_text())
    npm = next(row for row in config["updates"] if row["package-ecosystem"] == "npm")
    assert npm["directory"] == "/framework"
    assert npm["schedule"]["interval"] == "weekly"
    assert npm["open-pull-requests-limit"] == 3
    assert npm["groups"]["npm-minor-patch"]["update-types"] == ["minor", "patch"]


def test_lighthouse_limits_reject_sample_regressions():
    limits = json.loads((ROOT / "config/lighthouse_limits.json").read_text())
    good = {
        "categories": {"accessibility": {"score": 0.97}},
        "audits": {
            "cumulative-layout-shift": {"numericValue": 0.05},
            "total-byte-weight": {"numericValue": 1_000_000},
        },
    }
    assert validate(good, "/", limits) == []
    bad = json.loads(json.dumps(good))
    bad["categories"]["accessibility"]["score"] = 0.94
    bad["audits"]["cumulative-layout-shift"]["numericValue"] = 0.11
    bad["audits"]["total-byte-weight"]["numericValue"] = (
        limits["routes"]["/"]["max_transfer_bytes"] + 1
    )
    assert len(validate(bad, "/", limits)) == 3


def test_live_check_uses_fake_opener_and_checks_expected_endpoints(monkeypatch):
    import scripts.check_deploy_live as checker

    monkeypatch.setattr(checker, "COMMIT", "abc123")
    monkeypatch.setattr(checker, "RUN_ID", "42")
    sitemap = (
        "<urlset>"
        + "".join(
            f"<url><loc>https://plastiverse.live/{p}</loc></url>"
            for p in ["authors/a1/", "world/", "france/", "explore", "funding", "updates"]
        )
        + "</urlset>"
    )

    class Response:
        def __init__(self, path: str):
            self.status = 404 if "__deploy-check-missing-" in path else 200
            self.headers = Message()
            self.headers["Content-Type"] = (
                "application/xml"
                if path in {"/sitemap.xml", "/feed.xml"}
                else "application/json"
                if path in {"/build.json", "/data/global/regions.json"}
                else "text/javascript"
                if path.endswith("region_registry.js")
                else "text/plain"
                if path == "/robots.txt"
                else "text/html"
            )
            if path == "/sitemap.xml":
                self.body = sitemap.encode()
            elif path == "/build.json":
                self.body = b'{"commit":"abc123","run_id":"42"}'
            elif self.status == 404:
                self.body = b"<title>Not Found</title> Plastiverse Live"
            elif self.headers["Content-Type"] == "text/html":
                self.body = b"<title>Plastiverse Live</title>"
            else:
                self.body = b"ok"

        def read(self):
            return self.body

    def fake_opener(request, timeout):
        return Response(urlsplit(request.full_url).path)

    rows = check_once(fake_opener)
    assert len(rows) >= 22
    assert all(row.detail == "ok" for row in rows)
