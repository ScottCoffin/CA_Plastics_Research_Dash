"""EM-SCOPE-3: the scope shell (breadcrumb, scope switcher, view tabs) and its registry JSON."""
# ruff: noqa: E501

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
COMPONENT = ROOT / "framework" / "src" / "components" / "scope_shell.js"
TEMPLATES = ROOT / "framework" / "src" / "[scope]"

NODE_SCRIPT = r"""
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
globalThis.location = new URL("http://localhost/kenya/");
const mod = await import(pathToFileURL(process.argv[2]).href);
const kenya = {slug: "kenya", name: "Kenya", continent: "Africa", works: 266, authors: 217, institutions: 60,
  views: ["index", "evidence", "authors", "institutions", "network", "topics"], modules: []};
const ca = {slug: "california", name: "California", continent: "North America", works: 1972, authors: 2690, institutions: 2409,
  views: ["index", "evidence", "authors", "institutions", "network", "topics"], modules: [["Monitoring", "monitoring"], ["Funding", "funding"]]};
const tiny = {slug: "bermuda", name: "Bermuda", continent: "North America", works: 2, authors: 0, institutions: 1, modules: []};

// D2: a scope under 50 works has no tabs; 50 and above does.
assert.equal(mod.isSmallScope(tiny), true);
assert.equal(mod.isSmallScope({works: 50}), false);
assert.equal(mod.isSmallScope({works: null}), false);
assert.deepEqual(mod.scopeTabs(tiny, "index"), []);
assert.deepEqual(mod.evidenceSubTabs("authors"), []);
assert.deepEqual(mod.evidenceSubTabs("evidence"), [
  {label: "Works and evidence", href: "./evidence", current: true},
  {label: "Topic trends", href: "./topics", current: false},
]);
assert.deepEqual(mod.evidenceSubTabs("topics"), [
  {label: "Works and evidence", href: "./evidence", current: false},
  {label: "Topic trends", href: "./topics", current: true},
]);
const tabs = mod.scopeTabs(kenya, "authors");
assert.deepEqual(tabs.map((t) => t.label), ["Overview", "Evidence", "Authors", "Institutions", "Network"]);
assert.deepEqual(tabs.filter((t) => t.current).map((t) => t.label), ["Authors"]);
// Topics and the institution page belong to a tab.
assert.equal(mod.scopeTabs(kenya, "topics").find((t) => t.current).label, "Evidence");
assert.equal(mod.scopeTabs(kenya, "institution").find((t) => t.current).label, "Institutions");
const fundingKenya = {...kenya, views: [...kenya.views, "funding"]};
assert.equal(mod.scopeTabs(fundingKenya, "funding").find((t) => t.current).label, "Funding");
assert.equal(mod.scopeTabs(fundingKenya, "funding").find((t) => t.id === "funding").module, false);
assert.deepEqual(mod.scopeTabs({...kenya, views: ["index", "evidence"]}, "authors").map((t) => t.id), ["index", "evidence"]);
assert.deepEqual(mod.evidenceSubTabs("evidence", ["index", "evidence"]), []);
// Module tabs exist only where the registry lists the page.
const caTabs = mod.scopeTabs(ca, "funding");
assert.deepEqual(caTabs.filter((t) => t.module).map((t) => t.label), ["Monitoring", "Funding"]);
assert.equal(caTabs.find((t) => t.current).label, "Funding");

// Switcher: accents and case are ignored; names that start with the query come first.
const all = [kenya, ca, {slug: "cote-d-ivoire", name: "Côte d'Ivoire"}, {slug: "cuba", name: "Cuba"}];
assert.deepEqual(mod.matchScopes(all, "cote").map((r) => r.slug), ["cote-d-ivoire"]);
assert.deepEqual(mod.matchScopes(all, "ca").map((r) => r.slug), ["california"]);
assert.equal(mod.matchScopes(all, "").length, 4);
assert.equal(mod.matchScopes(all, "zzz").length, 0);
const aggregate = {slug: "world", name: "World", kind: "world", deepDiveReady: true};
const unreadyAggregate = {slug: "asia", name: "Asia", kind: "continent", deepDiveReady: false};
assert.deepEqual(mod.navigableScopes([kenya, aggregate, unreadyAggregate]).map((r) => r.slug), ["kenya", "world"]);
const root = new URL("https://plastiverse.live/");
const registry = [
  {slug: "norway", views: ["index", "evidence", "authors", "institutions", "network", "topics"]},
  {slug: "africa", kind: "continent", deepDiveReady: true, views: ["index", "evidence", "institutions"]},
  {slug: "asia", kind: "continent", deepDiveReady: false, views: ["index", "evidence", "authors"]},
];
assert.equal(mod.scopeHref("norway", "authors", root, registry), "https://plastiverse.live/norway/authors");
assert.equal(mod.scopeHref("norway", "topics", root, registry), "https://plastiverse.live/norway/topics");
assert.equal(mod.scopeHref("africa", "authors", root, registry), "https://plastiverse.live/africa/");
assert.equal(mod.scopeHref("africa", "topics", root, registry), "https://plastiverse.live/africa/");
assert.equal(mod.scopeHref("africa", "authors", root, registry), "https://plastiverse.live/africa/");
assert.equal(mod.scopeHref("asia", "authors", root, registry), "https://plastiverse.live/explore");
assert.equal(mod.scopeHref("norway", "about", root, registry), "https://plastiverse.live/norway/");

const crumbs = mod.crumbsHtml(kenya, root);
assert.ok(crumbs.includes('href="https://plastiverse.live/explore">World</a>'));
assert.ok(crumbs.includes('href="https://plastiverse.live/explore#scope=cont:Africa">Africa</a>'));
assert.ok(crumbs.includes('aria-current="page">Kenya'));
const northAmerica = mod.crumbsHtml(ca, root);
assert.ok(northAmerica.includes("#scope=cont:North%20America"));
console.log("scope shell ok");
"""


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    return node


def test_scope_shell_runtime_helpers(tmp_path: Path) -> None:
    script = tmp_path / "scope_shell_runtime.mjs"
    script.write_text(NODE_SCRIPT, encoding="utf-8")
    result = subprocess.run(
        [_node(), str(script), str(COMPONENT)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert "scope shell ok" in result.stdout


def test_templates_mount_the_shell_and_inline_no_region_list() -> None:
    for template in TEMPLATES.glob("*.md"):
        text = template.read_text(encoding="utf-8")
        assert "{{regions_menu}}" not in text, template.name
        assert "ntfy.sh" not in text, template.name
        assert "data-scope-shell=" in text, template.name
        assert "mountScopeShell(" in text, template.name


def test_regions_json_lists_every_atlas_region(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "build_region_routes", ROOT / "scripts" / "build_region_routes.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    from atlas.regions.atlas import AtlasRegion
    from atlas.regions.continents import continent_for

    data = tmp_path / "site" / "data" / "kenya"
    data.mkdir(parents=True)
    (data / "region.json").write_text(
        json.dumps({"iso": "KE", "stats": {"works_total": 7}}), encoding="utf-8"
    )
    (data / "index.json").write_text(json.dumps({"authors": [{}, {}]}), encoding="utf-8")
    payload = json.loads(
        module.render_regions_json(tmp_path, (AtlasRegion("kenya", "Kenya", True),))
    )
    assert payload["schema_version"] == "regions-v1"
    assert payload["regions"] == [
        {
            "slug": "kenya",
            "name": "Kenya",
            "kind": "country",
            "parent": None,
            "hostingTier": "pages",
            "views": list(module.SCOPE_VIEWS),
            "iso": "KE",
            "continent": "Africa",
            "works": 7,
            "authors": 2,
            "institutions": None,
            "modules": [],
        }
    ]
    assert continent_for("US-CA") == "North America"
    assert continent_for("zz") == "Other"
    assert continent_for("KE") == "Africa"


def test_regions_json_keeps_committed_counts_when_local_files_are_missing(tmp_path: Path) -> None:
    """A clean checkout of an R2-tier region has no index.json; --check must stay stable."""
    spec = importlib.util.spec_from_file_location(
        "build_region_routes", ROOT / "scripts" / "build_region_routes.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    from atlas.regions.atlas import AtlasRegion

    data = tmp_path / "site" / "data" / "kenya"
    data.mkdir(parents=True)
    (data / "region.json").write_text(json.dumps({"iso": "KE", "stats": {}}), encoding="utf-8")
    committed = tmp_path / module.REGIONS_JSON
    committed.parent.mkdir(parents=True, exist_ok=True)
    committed.write_text(
        json.dumps({"regions": [{"slug": "kenya", "authors": 217, "institutions": 60}]}),
        encoding="utf-8",
    )
    payload = json.loads(
        module.render_regions_json(tmp_path, (AtlasRegion("kenya", "Kenya", True),))
    )
    assert payload["regions"][0]["authors"] == 217
    assert payload["regions"][0]["institutions"] == 60
