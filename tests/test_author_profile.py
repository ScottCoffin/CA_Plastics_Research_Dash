from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_author_profile_runtime() -> None:
    result = subprocess.run(
        ["node", str(ROOT / "tests" / "author_profile_runtime.mjs")],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "author profile runtime checks passed" in result.stdout
