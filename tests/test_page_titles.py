"""Page titles name the brand once (SEO: no "X · Plastiverse Live | Plastiverse Live")."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

FRAMEWORK = Path(__file__).resolve().parents[1] / "framework"
POSTBUILD = FRAMEWORK / "scripts" / "postbuild.mjs"
BUILD_OUT = os.environ.get("ATLAS_FW_OUT")


def test_postbuild_drops_the_config_suffix_when_the_title_names_the_brand() -> None:
    source = POSTBUILD.read_text(encoding="utf-8")
    # The config title is "Plastiverse Live"; the old name stays for older builds.
    assert r"\| (?:CA Plastics Research Atlas|Plastiverse Live)<\/title>" in source


@pytest.mark.skipif(
    not BUILD_OUT or not (FRAMEWORK / BUILD_OUT / "about.html").is_file(),
    reason="set ATLAS_FW_OUT to a folder built by `npm run build` in framework/",
)
def test_built_pages_name_the_brand_once() -> None:
    doubled = []
    for page in (FRAMEWORK / BUILD_OUT).rglob("*.html"):
        match = re.search(r"<title>([^<]*)</title>", page.read_text(encoding="utf-8"))
        if match and match.group(1).count("Plastiverse Live") > 1:
            doubled.append(str(page.relative_to(FRAMEWORK / BUILD_OUT)))
    assert not doubled, doubled[:10]
