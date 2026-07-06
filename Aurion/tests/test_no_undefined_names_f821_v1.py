"""Regression lock: live code must have zero F821 (undefined name) findings.

Patch (2026-06-13): fixed 64 F821 undefined-name bugs across the engine
(`game/mvp/tick_runner.py`), the game API (`clients/game_api/service.py`),
studio, and ops tools. These were missing imports, broken `except ... from e`
clauses, and wrong variable names in untested branches (siege/craft paths,
REGISTER error-report blocks). Each would raise NameError at runtime if the
branch executed. This guard prevents the class from silently returning.

Also locks F823 (local referenced-before-assignment, e.g. a function-local
re-import shadowing a module import and breaking earlier uses) and F601
(duplicate dict-key literal that silently drops a value) — the same
correctness class, fixed in the same pass.

Reference-only `legacy_factory_src/` is excluded, matching conftest.py's
pytest collection exclusion.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.t0]

ROOT = Path(__file__).resolve().parents[1]


def test_no_undefined_names_in_live_code_v1() -> None:
    # Probe ruff availability; skip (do not false-pass) if the dev tool is absent.
    probe = subprocess.run(
        [sys.executable, "-m", "ruff", "--version"],
        capture_output=True,
        text=True,
    )
    if probe.returncode != 0:
        pytest.skip("ruff not installed in this environment")

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            ".",
            "--select",
            "F821,F823,F601",
            "--exclude",
            "legacy_factory_src",
            "--output-format",
            "concise",
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    codes = (": F821 ", ": F823 ", ": F601 ")
    offenders = [ln for ln in proc.stdout.splitlines() if any(c in ln for c in codes)]
    assert not offenders, (
        "Correctness lint regressions (F821 undefined / F823 unbound-local / "
        "F601 duplicate-key) in live code:\n" + "\n".join(offenders)
    )
