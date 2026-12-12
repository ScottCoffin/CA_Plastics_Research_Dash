from __future__ import annotations

import importlib.util
from pathlib import Path

from atlas.regions.hosting import hosting_sizes, hosting_tier
from atlas.regions.registry import load_registry

ROOT = Path(__file__).resolve().parents[1]


def _module():
    spec = importlib.util.spec_from_file_location(
        "write_r2_gitignore", ROOT / "scripts" / "write_r2_gitignore.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_committed_ignore_file_is_current() -> None:
    assert _module().main(["--check"]) == 0


def test_only_r2_tier_regions_are_listed() -> None:
    text = (ROOT / "site" / "data" / ".gitignore").read_text(encoding="utf-8")
    allowed = {
        line.removeprefix("!/").removesuffix("/**")
        for line in text.splitlines()
        if line.startswith("!/") and line.endswith("/**")
    }
    sizes = hosting_sizes(ROOT)
    pages = {
        region.slug
        for region in load_registry(ROOT / "regions/_registry.yml").regions
        if region.site_data_dir is not None
        and region.tier != "root"
        and region.status != "retired"
        and hosting_tier(region.slug, sizes.get(region.slug, (0, 0))) == "pages"
    }
    assert allowed == pages | {"global"}
    assert "/*/*" in text.splitlines()
    assert "!/*/region.json" in text.splitlines()
    assert "!/*/ambassador_institutions.json" in text.splitlines()
    assert "!/*/modules/" in text.splitlines()
