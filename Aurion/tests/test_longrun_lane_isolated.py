from __future__ import annotations

import os
from pathlib import Path

import pytest

@pytest.mark.t0
def test_no_longrun_tests_in_default_suite() -> None:
    """Prevent accidental drift of longrun tests back into the default lane.

    Rationale: the default lane is expected to be stable and predictable.
    Longrun/soak tests live under tests_longrun/ and are invoked explicitly.
    """

    repo_root = Path(__file__).resolve().parents[1]
    tests_root = repo_root / "tests"
    assert tests_root.exists() and tests_root.is_dir()

    offenders: list[str] = []
    for base, _dirs, files in os.walk(tests_root):
        for fn in sorted(files):
            if not fn.endswith(".py"):
                continue
            if fn == "test_longrun_lane_isolated.py":
                # This file contains string literals used for scanning.
                continue
            p = Path(base) / fn
            try:
                txt = p.read_text(encoding="utf-8")
            except OSError:
                continue
            # Match only real marker usage, not documentation.
            if (
                "@pytest.mark.longrun" in txt
                or "pytestmark = pytest.mark.longrun" in txt
                or "pytestmark=pytest.mark.longrun" in txt
            ):
                rel = str(p.relative_to(repo_root)).replace("\\", "/")
                offenders.append(rel)

    assert offenders == [], "Longrun markers found in default tests/: " + ", ".join(offenders)
