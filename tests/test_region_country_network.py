from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "tests" / "framework_region_country_network_runtime.mjs"
TEMPLATE = ROOT / "framework" / "src" / "[scope]" / "network.md"
NETWORK_VIEW = ROOT / "framework" / "src" / "components" / "network.js"


def test_region_country_network_runtime() -> None:
    node = shutil.which("node")
    if node is None:
        raise AssertionError("Node.js is required for the region country network runtime test")
    subprocess.run([node, str(RUNTIME)], cwd=ROOT, check=True)


def test_region_network_template_has_country_toggle_and_lazy_mount() -> None:
    template = TEMPLATE.read_text(encoding="utf-8")
    assert 'data-network-view="authors" aria-pressed="true">Authors</button>' in template
    assert 'data-network-view="countries" aria-pressed="false">Countries</button>' in template
    assert 'id="countries-network-view" class="net-countries"' in template
    assert 'graph") === "countries"' in template
    assert "if (countries && !countriesMounted)" in template
    assert "countriesMounted = true; mountCountryNetwork(countriesView, {slug: scope})" in template
    assert template.index("Each dot represents an author") > template.index(
        'id="authors-network-view"'
    )


def test_author_network_preserves_country_view_hash() -> None:
    view = NETWORK_VIEW.read_text(encoding="utf-8")
    assert 'new URLSearchParams(window.location.hash.slice(1)).get("graph")' in view
    assert 'graph === "countries"' in view
