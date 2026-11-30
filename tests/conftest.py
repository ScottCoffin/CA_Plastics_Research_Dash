"""Session setup shared by the test suite."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SYNC_SHARED = ROOT / "framework" / "scripts" / "sync_shared.mjs"


@pytest.fixture(scope="session", autouse=True)
def framework_shared_helpers() -> None:
    """Create framework/src/components/shared/ (gitignored copies of site/assets) once.

    `npm run build` runs sync_shared.mjs first; Node runtime checks that import components such
    as region_page.js need the same copies in a fresh checkout, where CI runs tests before the
    build. Without Node the Node-based tests fail or skip on their own.
    """
    node = shutil.which("node")
    if node and SYNC_SHARED.is_file():
        subprocess.run([node, str(SYNC_SHARED)], cwd=ROOT, check=True, capture_output=True)
