"""GP-SCALE and EM-SCOPE-3 route registry and receipt generation checks."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from atlas.regions.atlas import (
    AtlasRegion,
    atlas_regions,
    region_routes,
    templated_slugs,
    valid_region_name,
)
from atlas.regions.hosting import HOSTING_SIZES, PAGES_LIMIT

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_region_routes", ROOT / "scripts" / "build_region_routes.py"
)
assert SPEC and SPEC.loader
BRR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BRR)

REGISTRY = """\
schema_version: 1
regions:
  - slug: global
    name: Global
    tier: root
    parent: null
    status: active
    predicate: null
  - slug: california
    name: California
    tier: A
    parent: null
    status: active
    site_data_dir: site/data/california
    predicate:
      country_codes: ["US"]
  - slug: norway
    name: Norway
    tier: A
    parent: null
    status: planned
    site_data_dir: site/data/norway
    predicate:
      country_codes: ["NO"]
  - slug: ghost
    name: Ghost
    tier: A
    parent: null
    status: planned
    site_data_dir: site/data/ghost
    predicate:
      country_codes: ["GX"]
  - slug: oldland
    name: Oldland
    tier: A
    parent: null
    status: retired
    site_data_dir: site/data/oldland
    predicate:
      country_codes: ["OL"]
  - slug: nodata
    name: Nodata
    tier: A
    parent: null
    status: planned
    predicate:
      country_codes: ["ND"]
"""
ROUTES = [["Authors", "authors"], ["About", "about"]]


def make_tree(root: Path, *, with_index: tuple[str, ...] = ("california", "norway")) -> Path:
    (root / "regions").mkdir(parents=True)
    (root / "regions" / "_registry.yml").write_text(REGISTRY, encoding="utf-8")
    for slug in ("california", "norway", "ghost", "oldland"):
        folder = root / "site" / "data" / slug
        folder.mkdir(parents=True)
        if slug in with_index:
            (folder / "index.json").write_text("{}", encoding="utf-8")
    routes = root / "framework" / "region_templates"
    routes.mkdir(parents=True)
    (routes / "routes.json").write_text(json.dumps(ROUTES), encoding="utf-8")
    shared = root / "framework" / "src" / "[scope]"
    shared.mkdir(parents=True)
    (shared / "index.md").write_text("parameterised", encoding="utf-8")
    (root / "framework" / "src" / "components").mkdir(parents=True)
    return root


def test_atlas_regions_keeps_registry_order_and_filters(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    assert atlas_regions(root) == (
        AtlasRegion("california", "California", templated=False),
        AtlasRegion("norway", "Norway", templated=True),
    )
    assert templated_slugs(root) == ("norway",)


def test_region_without_index_json_or_retired_is_excluded(tmp_path: Path) -> None:
    root = make_tree(tmp_path, with_index=("california",))
    assert [r.slug for r in atlas_regions(root)] == ["california"]


def test_r2_pages_still_resolve_after_large_index_is_removed_from_git(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    folder = root / "site/data/norway"
    index = folder / "index.json"
    with index.open("wb") as output:
        output.truncate(PAGES_LIMIT + 1)
    (folder / "region.json").write_text("{}", encoding="utf-8")
    assert BRR.main(["--root", str(root)]) == 0
    assert json.loads((root / HOSTING_SIZES).read_bytes())["norway"] == [
        PAGES_LIMIT + 3,
        PAGES_LIMIT + 1,
    ]
    assert 'hostingTier: "r2"' in (root / BRR.REGISTRY_JS).read_text(encoding="utf-8")
    index.unlink()
    assert BRR.main(["--root", str(root), "--check"]) == 0
    assert atlas_regions(root)[1].hosting_tier == "r2"

    index.write_text("{}", encoding="utf-8")
    (folder / "work_text").mkdir()
    (folder / "work_text/abstracts.json").write_text("{}", encoding="utf-8")
    assert BRR.main(["--root", str(root)]) == 0
    assert atlas_regions(root)[1].hosting_tier == "pages"
    assert json.loads((root / HOSTING_SIZES).read_bytes()) == {}


def test_templated_region_name_must_be_letters_and_safe_punctuation(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    registry = root / "regions" / "_registry.yml"
    registry.write_text(REGISTRY.replace("name: Norway", "name: Nor<way>"), encoding="utf-8")
    with pytest.raises(ValueError, match="letters"):
        atlas_regions(root)


@pytest.mark.parametrize(
    "name", ["Norway", "Côte d'Ivoire", "St. Kitts (Nevis)", "Bosnia-Herzegovina"]
)
def test_safe_region_names_are_accepted(name: str) -> None:
    assert valid_region_name(name)


@pytest.mark.parametrize("name", ["Norway2", "A&B", "<b>x</b>", "a/b", 'say "hi"', "Norway;"])
def test_unsafe_region_names_are_rejected(name: str) -> None:
    assert not valid_region_name(name)


def test_region_routes_reads_routes_json(tmp_path: Path) -> None:
    assert region_routes(make_tree(tmp_path)) == (("Authors", "authors"), ("About", "about"))


def _module_payload(slug="norway", module="policy"):
    return {
        "schema_version": "scope-module-v1",
        "scope": {"slug": slug, "name": "Norway", "kind": "country"},
        "module": module,
        "generated_at": "2026-12-09T12:00:00Z",
        "items": [
            {
                "id": "item-1",
                "title": "Example",
                "url": "https://example.org/",
                "kind": "policy",
                "note": None,
                "jurisdiction": "Norway",
                "source_ids": ["source-1"],
            }
        ],
        "provenance": [
            {
                "source_id": "source-1",
                "name": "Example source",
                "url": None,
                "checked_at": None,
                "basis": "curated",
                "citation": None,
            }
        ],
        "privacy": {"public_only": True, "contains_personal_data": False},
    }


def test_country_modules_require_valid_matching_payloads_and_ca_stays_file_based(tmp_path, capsys):
    root = make_tree(tmp_path)
    module_dir = root / "site/data/norway/modules"
    module_dir.mkdir()
    (module_dir / "policy.json").write_text(json.dumps(_module_payload()), encoding="utf-8")
    (module_dir / "funding.json").write_text("not json", encoding="utf-8")
    (module_dir / "resources.json").write_text(
        json.dumps(_module_payload(slug="brazil", module="resources")), encoding="utf-8"
    )
    # California's four tabs continue to follow its existing page files, regardless of payloads.
    california = root / "framework/src/california"
    california.mkdir()
    for key, _ in BRR.CALIFORNIA_MODULE_PAGES:
        (california / f"{key}.md").write_text("page", encoding="utf-8")

    rendered = BRR.render_regions_json(root, atlas_regions(root))
    rows = {row["slug"]: row for row in json.loads(rendered)["regions"]}
    assert rows["norway"]["modules"] == [["Policy", "policy"]]
    assert "funding" in rows["norway"]["views"]
    assert rows["california"]["modules"] == [
        [label, key] for key, label in BRR.CALIFORNIA_MODULE_PAGES
    ]
    errors = capsys.readouterr().err
    assert "norway/modules/funding.json: invalid JSON" in errors
    assert "norway/modules/resources.json: scope/module mismatch" in errors
    assert BRR.main(["--root", str(root)]) == 0
    assert BRR.main(["--check", "--root", str(root)]) == 0


def test_r2_missing_modules_directory_preserves_committed_presence(tmp_path):
    root = make_tree(tmp_path)
    norway = next(region for region in atlas_regions(root) if region.slug == "norway")
    r2_norway = AtlasRegion(norway.slug, norway.name, templated=True, hosting_tier="r2")
    (root / BRR.REGIONS_JSON).parent.mkdir(parents=True, exist_ok=True)
    (root / BRR.REGIONS_JSON).write_text(
        json.dumps({"regions": [{"slug": "norway", "modules": [["Policy", "policy"]]}]}),
        encoding="utf-8",
    )
    rendered = BRR.render_regions_json(root, (r2_norway,))
    row = json.loads(rendered)["regions"][0]
    assert row["modules"] == [["Policy", "policy"]]


def test_r2_validated_funding_payload_adds_registry_presence(tmp_path):
    root = make_tree(tmp_path)
    norway = next(region for region in atlas_regions(root) if region.slug == "norway")
    r2_norway = AtlasRegion(norway.slug, norway.name, templated=True, hosting_tier="r2")
    module_dir = root / "site/data/norway/modules"
    module_dir.mkdir()
    payload = {
        "schema_version": "scope-module-v1",
        "scope": {"slug": "norway", "name": "Norway", "kind": "country"},
        "module": "funding",
        "generated_at": "2026-12-09T00:00:00Z",
        "items": [
            {
                "id": "award-1",
                "title": "Public award",
                "url": "https://example.org/award",
                "source_ids": ["source-1"],
                "start": None,
                "end": None,
                "recipient_state": None,
                "record_type": "award",
                "funder": "Public funder",
                "recipient": "Public recipient",
                "program": None,
                "fiscal_year": None,
                "amount": None,
                "currency": None,
                "amount_basis": None,
                "scope_basis": "recipient",
                "plastic_related": True,
            }
        ],
        "provenance": [
            {
                "source_id": "source-1",
                "name": "Example source",
                "url": "https://example.org/",
                "checked_at": "2026-12-09",
                "basis": "award",
                "citation": "Public award listing",
            }
        ],
        "privacy": {"public_only": True, "contains_personal_data": False},
    }
    (module_dir / "funding.json").write_text(json.dumps(payload), encoding="utf-8")

    rendered = BRR.render_regions_json(root, (r2_norway,))
    row = json.loads(rendered)["regions"][0]

    assert row["modules"] == [["Funding", "funding"]]


def test_shared_scope_pages_and_concrete_route_inventory() -> None:
    pages = ROOT / "framework" / "src" / "[scope]"
    expected = {
        "about",
        "authors",
        "evidence",
        "funding",
        "glossary",
        "index",
        "institution",
        "institutions",
        "monitoring",
        "network",
        "policy",
        "resources",
        "search",
        "topics",
    }
    assert {path.stem for path in pages.glob("*.md")} == expected
    for path in pages.glob("*.md"):
        source = path.read_text(encoding="utf-8")
        assert "const scope = observable.params.scope;" in source, path.name
        assert "region.slug === scope && region.templated" in source, path.name
    config = (ROOT / "framework" / "observablehq.config.js").read_text(encoding="utf-8")
    assert "dynamicPaths: scopeDynamicPaths()" in config
    assert '"index", ...routes.map(([, route]) => route), "institution", "topics"' in config
    topics = (pages / "topics.md").read_text(encoding="utf-8")
    assert "__ATLAS_SCOPE_NAME__" not in topics
    assert "ATLAS-SCOPE-NAME-TOKEN" in topics


def test_postbuild_preserves_framework_titles_and_replaces_all_scope_tokens() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    script = r"""
import assert from "node:assert/strict";
import {fixHtml} from "./scripts/postbuild.mjs";
function socialOnce(html) {
  for (const key of ["og:type", "og:site_name", "og:title", "og:description", "og:url",
    "og:image", "og:image:width", "og:image:height", "og:image:alt"]) {
    assert.equal((html.match(new RegExp(`property=\\"${key}\\"`, "g")) || []).length, 1, key);
  }
  assert.equal((html.match(/name="twitter:card"/g) || []).length, 1);
  assert.ok(html.includes("summary_large_image"));
}
const globalHome = fixHtml(
  '<html><head><title>Plastiverse Live</title>' +
    '<meta name="description" content="A living evidence map."></head><body></body></html>',
  "index"
);
socialOnce(globalHome);
assert.ok(globalHome.includes('property="og:url" content="https://plastiverse.live/"'));
const authorsHtml = '<html><head><title>Authors | Plastiverse Live</title></head>' +
  '<body>ATLAS-SCOPE-NAME-TOKEN</body></html>';
const authors = fixHtml(
  authorsHtml,
  "kenya/authors"
);
assert.ok(authors.includes("<title>Authors · Kenya | Plastiverse Live</title>"));
assert.ok(authors.includes(
  '<meta name="description" content="Find researchers who study plastics in Kenya, ' +
  'with their publications and topics.">'
));
assert.ok(authors.includes("Kenya</body>"));
socialOnce(authors);
const aggregate = fixHtml(
  "<html><head></head><body>World</body></html>",
  "world/evidence",
  [{slug: "world", name: "World", kind: "world", templated: true}]
);
assert.ok(aggregate.includes(
  '<link rel="canonical" href="https://plastiverse.live/world/evidence">'
));
const social = fixHtml(
  '<html><head><title>Evidence | Plastiverse Live</title>' +
    '<meta name="description" content="Generic.">' +
    '<meta property="og:title" content="Evidence">' +
    '<meta property="og:description" content="Generic."></head><body></body></html>',
  "a-b/evidence",
  [{slug: "a-b", name: "A & B", kind: "continent", templated: true}]
);
assert.ok(social.includes("<title>Evidence map · A &amp; B | Plastiverse Live</title>"));
assert.ok(social.includes(
  '<meta name="description" content="Evidence map of plastics research in A &amp; B: ' +
  'filter studies by topic, year and source.">'
));
socialOnce(social);
assert.ok(social.includes('property="og:image" content="https://plastiverse.live/assets/social_card.jpg"'));
assert.ok(social.includes(
  '<meta property="og:title" content="Evidence map · A &amp; B | Plastiverse Live">'
));
assert.ok(social.includes(
  '<meta property="og:description" content="Evidence map of plastics research in A &amp; B: ' +
  'filter studies by topic, year and source.">'
));
const countryIndex = fixHtml(
  "<html><head></head><body>Kenya</body></html>",
  "kenya/index",
  [{slug: "kenya", name: "Kenya", kind: "country", templated: true}]
);
assert.ok(countryIndex.includes(
  '<link rel="canonical" href="https://plastiverse.live/kenya/">'
));
const countryWithTitle = fixHtml(
  '<html><head><title>Kenya</title>' +
    '<meta name="description" content="Country view."></head><body></body></html>',
  "kenya/index",
  [{slug: "kenya", name: "Kenya", kind: "country", templated: true}]
);
socialOnce(countryWithTitle);
assert.ok(countryWithTitle.includes('property="og:title" content="Kenya | Plastiverse Live"'));
const countryModule = fixHtml(
  "<html><head></head><body>Kenya monitoring</body></html>",
  "kenya/monitoring",
  [{slug: "kenya", name: "Kenya", kind: "country", templated: true}]
);
assert.ok(countryModule.includes(
  '<link rel="canonical" href="https://plastiverse.live/kenya/monitoring">'
));
const california = fixHtml(
  "<html><head></head><body>California</body></html>",
  "california/index",
  [{slug: "california", name: "California", kind: "country", templated: false}]
);
// The static California home gets its canonical from assemble.py, not postbuild.
assert.ok(!california.includes('rel="canonical"'));
for (const route of ["policy", "evidence", "authors"]) {
  const page = fixHtml(
    "<html><head></head><body>California</body></html>",
    `california/${route}`,
    [{slug: "california", name: "California", kind: "country", templated: false}]
  );
  assert.ok(page.includes(
    `<link rel="canonical" href="https://plastiverse.live/california/${route}">`
  ));
}
const californiaHomeWithCanonical = fixHtml(
  '<html><head><link rel="canonical" href="https://plastiverse.live/california/"></head>' +
    '<body>California</body></html>',
  "california/index",
  [{slug: "california", name: "California", kind: "country", templated: false}]
);
assert.equal((californiaHomeWithCanonical.match(/rel="canonical"/g) || []).length, 1);
const styleguide = fixHtml(
  '<html><head><meta name="robots" content="noindex, nofollow"></head>' +
    '<body>Internal</body></html>',
  "california/styleguide",
  [{slug: "california", name: "California", kind: "country", templated: false}]
);
assert.ok(!styleguide.includes('rel="canonical"'));
assert.ok(!styleguide.includes('property="og:type"'));
const quality = fixHtml(
  "<html><head></head><body>Internal dashboard</body></html>",
  "california/quality",
  [{slug: "california", name: "California", kind: "country", templated: false}]
);
assert.ok(!quality.includes('rel="canonical"'));
const expert = fixHtml(
  "<html><head></head><body>Expert</body></html>",
  "california/expert",
  [{slug: "california", name: "California", kind: "country", templated: false}]
);
assert.ok(!expert.includes('rel="canonical"'));
// Noindex aggregate utility pages (search) keep their canonical: the deploy check requires it.
const worldSearch = fixHtml(
  '<html><head><meta name="robots" content="noindex, nofollow"></head><body>Search</body></html>',
  "world/search",
  [{slug: "world", name: "World", kind: "world", templated: true}]
);
assert.ok(worldSearch.includes(
  '<link rel="canonical" href="https://plastiverse.live/world/search">'
));
assert.ok(!worldSearch.includes('property="og:type"'));
const unknownScope = fixHtml(
  "<html><head></head><body>Unknown</body></html>",
  "unknown/evidence",
  [{slug: "world", name: "World", kind: "world", templated: true}]
);
assert.ok(!unknownScope.includes('rel="canonical"'));
const overviewHtml = '<html><head><title>Kenya \u00b7 Plastiverse Live | ' +
  'Plastiverse Live</title></head><body>Kenya</body></html>';
const overview = fixHtml(
  overviewHtml,
  "kenya/index"
);
// The brand is named once: the Framework " | Plastiverse Live" suffix is dropped.
assert.ok(overview.includes("<title>Kenya | Plastiverse Live</title>"));
const coteHtml = '<html><head><title>ATLAS-SCOPE-NAME-TOKEN \u00b7 Plastiverse Live | ' +
  'Plastiverse Live</title></head><body></body></html>';
const cote = fixHtml(
  coteHtml,
  "cote-d-ivoire/index"
);
assert.ok(cote.includes("<title>C\u00f4te d&#x27;Ivoire | Plastiverse Live</title>"));
assert.throws(
  () => fixHtml(
    "<html><head></head><body>" + "ATLAS-SCOPE-NAME-TOKEN</body></html>",
    "unknown/page"
  ),
  /Unreplaced scope placeholder/
);
"""
    result = subprocess.run(
        [node, "--input-type=module", "-e", script],
        cwd=ROOT / "framework",
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]


def test_framework_dynamic_paths_exclude_california_and_unregistered_scopes() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    script = r"""
import config, {scopeDynamicPaths} from "./observablehq.config.js";
import {ATLAS_REGIONS, REGION_ROUTES} from "./src/components/region_registry.js";
const aggregateSlugs = ATLAS_REGIONS
  .filter(({kind}) => kind === "world" || kind === "continent")
  .map(({slug}) => slug);
const expected = scopeDynamicPaths(ATLAS_REGIONS, REGION_ROUTES);
process.stdout.write(JSON.stringify({actual: config.dynamicPaths, expected, aggregateSlugs}));
"""
    result = subprocess.run(
        [node, "--input-type=module", "-e", script],
        cwd=ROOT / "framework",
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    built = json.loads(result.stdout)
    paths = built["actual"]
    assert paths == built["expected"]
    scope_routes = {path.split("/")[1] for path in paths}
    assert "california" not in scope_routes
    assert "china" in scope_routes
    assert "/china/index" in paths and "/china/institution" in paths
    # Ten views per scope, plus one route per present data module (EM-SCOPE-4) or the
    # Funding view, which every country has (FUNDING-PARITY) and World/continents do not.
    module_paths = [
        path
        for path in paths
        if path.rsplit("/", 1)[-1] in {"monitoring", "funding", "policy", "resources"}
    ]
    assert len(paths) == len(scope_routes) * 10 + len(module_paths)
    aggregate_slugs = set(built["aggregateSlugs"])
    assert aggregate_slugs == scope_routes.intersection({slug for slug, *_ in BRR.AGGREGATES})
    for slug in aggregate_slugs:
        assert f"/{slug}/index" in paths and f"/{slug}/topics" in paths
        assert f"/{slug}/funding" not in paths
    for slug in scope_routes - aggregate_slugs:
        assert f"/{slug}/funding" in paths
        assert len([path for path in paths if path.startswith(f"/{slug}/")]) == 11
    assert not any("/unregistered-test-scope/" in path for path in paths)


def test_registry_js_lists_regions_and_routes() -> None:
    js = BRR.render_registry_js(
        (
            AtlasRegion("california", "California", templated=False),
            AtlasRegion("norway", "Norway", templated=True),
        ),
        (("Authors", "authors"),),
        scope_rows=[
            {"slug": "california", "modules": [["Policy", "policy"]]},
            {"slug": "norway", "modules": [["Policy", "policy"]]},
        ],
    )
    assert 'slug: "norway", name: "Norway", kind: "country", parent: null' in js
    assert 'views: Object.freeze(["index", "evidence", "authors",' in js
    assert '"network", "topics", "funding"])' in js
    assert 'hostingTier: "pages", views: Object.freeze(' in js
    assert "institutions: null, templated: true" in js
    assert 'modules: Object.freeze(["policy"])' in js
    assert '  Object.freeze(["Authors", "authors"]),\n' in js
    assert "framework/src/[scope]" in js
    assert js.endswith("]);\n")


def test_aggregate_registry_rows_are_flagged_and_read_counts_from_aggregate_root(
    tmp_path, monkeypatch
):
    root = make_tree(tmp_path)
    aggregate_root = root / "aggregate-output"
    region = aggregate_root / "world"
    region.mkdir(parents=True)
    (region / "region.json").write_text(
        json.dumps(
            {"stats": {"works_total": 136074, "authors_total": 325070, "institutions_total": 19206}}
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("ATLAS_AGGREGATE_ROUTES", "1")
    assert BRR.main(["--root", str(root), "--aggregate-root", str(aggregate_root)]) == 0
    rows = json.loads((root / BRR.REGIONS_JSON).read_text(encoding="utf-8"))["regions"]
    aggregates = [row for row in rows if row["kind"] in {"world", "continent"}]
    assert [row["slug"] for row in aggregates] == [slug for slug, *_ in BRR.AGGREGATES]
    assert aggregates[0] == {
        "slug": "world",
        "name": "World",
        "kind": "world",
        "parent": None,
        "hostingTier": "r2",
        "views": BRR.AGGREGATE_VIEWS,
        "deepDiveReady": True,
        "works": 136074,
        "authors": 325070,
        "institutions": 19206,
    }
    assert "topics" in aggregates[0]["views"]
    js = (root / BRR.REGISTRY_JS).read_text(encoding="utf-8")
    assert 'slug: "africa", name: "Africa", kind: "continent", parent: "world"' in js
    assert (
        "works: 136074, authors: 325070, institutions: 19206, "
        "modules: Object.freeze([]), templated: true, deepDiveReady: true"
    ) in js
    assert BRR.main(["--check", "--root", str(root), "--aggregate-root", str(aggregate_root)]) == 0

    assert BRR.main(["--root", str(root)]) == 0
    rows = json.loads((root / BRR.REGIONS_JSON).read_text(encoding="utf-8"))["regions"]
    assert next(row for row in rows if row["slug"] == "world")["works"] == 136074

    # A delta build that leaves World out keeps its published counts.
    other = root / "delta-output"
    (other / "africa").mkdir(parents=True)
    (other / "africa/region.json").write_text('{"stats": {"works_total": 9}}', encoding="utf-8")
    assert BRR.main(["--root", str(root), "--aggregate-root", str(other)]) == 0
    rows = json.loads((root / BRR.REGIONS_JSON).read_text(encoding="utf-8"))["regions"]
    works = {row["slug"]: row["works"] for row in rows}
    assert (works["world"], works["africa"]) == (136074, 9)

    monkeypatch.setenv("ATLAS_AGGREGATE_ROUTES", "0")
    assert BRR.main(["--root", str(root)]) == 0
    rows = json.loads((root / BRR.REGIONS_JSON).read_text(encoding="utf-8"))["regions"]
    assert not any(row["slug"] in {slug for slug, *_ in BRR.AGGREGATES} for row in rows)


def _allowlist(root: Path, slug: str) -> None:
    folder = root / "site" / "data" / slug
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ambassador_institutions.json").write_text('{"institutions": []}', encoding="utf-8")


def test_worker_regions_ts_tracks_only_allowlist_files(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    _allowlist(root, "california")
    assert BRR.main(["--root", str(root)]) == 0
    ts = (root / "worker" / "src" / "regions.generated.ts").read_text(encoding="utf-8")
    assert 'export const REGIONS = ["california"] as const;\n' in ts
    assert ts.count('import r_california from "../../site/data/california/') == 1

    _allowlist(root, "norway")
    assert BRR.main(["--root", str(root)]) == 0
    ts = (root / "worker" / "src" / "regions.generated.ts").read_text(encoding="utf-8")
    assert 'export const REGIONS = ["california", "norway"] as const;\n' in ts
    assert BRR.main(["--check", "--root", str(root)]) == 0


def test_worker_regions_ts_maps_hyphenated_slug_to_identifier() -> None:
    ts = BRR.render_worker_regions_ts(("south-sudan",))
    assert (
        'import r_south_sudan from "../../site/data/south-sudan/ambassador_institutions.json";'
        in ts
    )
    assert '  "south-sudan": r_south_sudan,\n' in ts


def test_worker_regions_ts_rejects_unsafe_slug() -> None:
    with pytest.raises(ValueError, match="not lowercase"):
        BRR.render_worker_regions_ts(('x"; evil',))


def test_registry_check_ignores_per_country_markdown(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    assert BRR.main(["--root", str(root)]) == 0
    stray = root / "framework" / "src" / "norway" / "extra.md"
    stray.parent.mkdir()
    stray.write_text("old generated page", encoding="utf-8")
    shared_page = root / "framework" / "src" / "[scope]" / "index.md"
    shared_page.write_text("changed shared page", encoding="utf-8")
    assert BRR.main(["--check", "--root", str(root)]) == 0
    assert shared_page.read_text(encoding="utf-8") == "changed shared page"


def test_registry_check_detects_stale_generated_outputs(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    assert BRR.main(["--root", str(root)]) == 0
    (root / BRR.REGISTRY_JS).write_text("drifted\n", encoding="utf-8")
    assert BRR.main(["--check", "--root", str(root)]) == 1


def test_registry_only_limits_generation_to_framework_registry(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    assert BRR.main(["--root", str(root), "--registry-only"]) == 0
    assert (root / BRR.REGISTRY_JS).is_file()
    assert not (root / BRR.REGIONS_JSON).exists()


def test_unset_flag_keeps_the_committed_aggregate_state(tmp_path, monkeypatch) -> None:
    root = make_tree(tmp_path)
    monkeypatch.setenv("ATLAS_AGGREGATE_ROUTES", "1")
    assert BRR.main(["--root", str(root)]) == 0
    monkeypatch.delenv("ATLAS_AGGREGATE_ROUTES")
    # CI, the weekly ingest and region batches run without the variable: rows stay, --check passes.
    assert BRR.aggregate_routes_enabled(root) is True
    assert BRR.main(["--check", "--root", str(root)]) == 0
    monkeypatch.setenv("ATLAS_AGGREGATE_ROUTES", "0")
    assert BRR.aggregate_routes_enabled(root) is False
    assert BRR.main(["--check", "--root", str(root)]) == 1
    assert BRR.main(["--root", str(root)]) == 0
    monkeypatch.delenv("ATLAS_AGGREGATE_ROUTES")
    assert BRR.aggregate_routes_enabled(root) is False


def test_aggregates_have_no_funding_view_until_attribution_is_validated() -> None:
    # EXPLORE-DEEPDIVE contract section 7 question 3: no World/continent Funding tab (or page)
    # until a scope-attributed funding module passes the module contract.
    assert "funding" not in BRR.AGGREGATE_VIEWS


def test_aggregate_slugs_are_checked_against_countries_and_top_level_routes(tmp_path) -> None:
    root = make_tree(tmp_path)
    (root / "framework" / "src" / "world").mkdir()
    (root / "framework" / "src" / "world" / "index.md").write_text("route", encoding="utf-8")
    with pytest.raises(ValueError, match="world"):
        BRR.expected_outputs(root, aggregate_routes=True)

    (root / "framework" / "src" / "world" / "index.md").unlink()
    (root / "framework" / "src" / "world").rmdir()
    registry = root / "regions" / "_registry.yml"
    registry.write_text(
        REGISTRY
        + "  - slug: world\n    name: World\n    tier: A\n"
        + "    parent: null\n    status: active\n    predicate: null\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="world"):
        BRR.expected_outputs(root)


def test_region_header_groups_ready_aggregates_separately() -> None:
    config = ROOT / "framework" / "observablehq.config.js"
    script = (
        f"import({json.dumps(config.resolve().as_uri())}).then(m => {{\n"
        '  process.stdout.write(m.default.header({title:"World",path:"/world/index"}));\n'
        "})"
    )
    result = subprocess.run(
        [
            shutil.which("node") or "node",
            "--input-type=module",
            "-e",
            script,
        ],
        cwd=ROOT / "framework",
        capture_output=True,
        text=True,
        check=True,
    )
    header = result.stdout
    assert 'aria-label="World and continents"' in header
    assert all(f'href="./{slug}/"' in header for slug, *_ in BRR.AGGREGATES)
    assert 'href="./world/funding"' not in header
    assert "funding" in BRR.SCOPE_VIEWS


def test_california_total_comes_from_its_own_collection(tmp_path):
    root = make_tree(tmp_path)
    folder = root / "site/data/california"
    (folder / "region.json").write_text('{"stats": {"works_total": 1989}}', encoding="utf-8")
    (folder / "index.json").write_text('{"counts": {"works": 1970}}', encoding="utf-8")
    assert BRR.main(["--root", str(root)]) == 0
    rows = json.loads((root / BRR.REGIONS_JSON).read_text(encoding="utf-8"))["regions"]
    assert next(row for row in rows if row["slug"] == "california")["works"] == 1970
