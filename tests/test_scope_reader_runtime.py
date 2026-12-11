from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_scope_reader_runtime_urls_and_lazy_pages() -> None:
    node = shutil.which("node")
    assert node, "Node.js is required for scope reader runtime checks"
    subprocess.run(
        [node, str(ROOT / "tests" / "framework_scope_reader_runtime.mjs")],
        cwd=ROOT,
        check=True,
    )


def test_aggregate_reader_partition_loading_and_links_are_capability_gated() -> None:
    experts = (ROOT / "framework/src/components/experts.js").read_text(encoding="utf-8")
    institutions = (ROOT / "framework/src/components/institutions.js").read_text(encoding="utf-8")
    network = (ROOT / "framework/src/components/network.js").read_text(encoding="utf-8")
    search = (ROOT / "site/assets/site_search.js").read_text(encoding="utf-8")

    assert "mountExperts(scope = regionSlug())" in experts
    assert 'loadJson("views/authors_search.json"' in experts
    assert "scope.index.partitions.map" in experts
    assert "authorProfileHref(" in search
    assert "mountInstitutions(scope = regionSlug())" in institutions
    assert 'loadJson("views/institutions_index.json"' in institutions
    assert "views/institutions_index/${key}.json" in institutions
    assert "institutionPageUrl(institution.inst_id)" in institutions
    assert "mountNetwork(scope = regionSlug())" in network
    assert 'row?.kind === "world" || row?.kind === "continent"' in network
    assert 'aggregate ? "views/network.json" : "network.json"' in network
    assert 'REGION_ROW.kind === "world" || REGION_ROW.kind === "continent"' in search
    assert "in preparation" not in search.lower()

    overview = (ROOT / "framework/src/components/region_page.js").read_text(encoding="utf-8")
    assert "This view's data could not be loaded." in overview
    assert "data-region-retry" in overview
    assert 'textContent = "Network unavailable."' in network
    assert 'retry.textContent = "Retry"' in network
    assert 'replaceChildren("Could not load the evidence data. ", retry)' in (
        ROOT / "framework/src/components/evidence.js"
    ).read_text(encoding="utf-8")
    assert 'id="expert-retry"' in experts
    assert 'id="institution-retry"' in institutions
    assert "The search data could not be loaded." in search
