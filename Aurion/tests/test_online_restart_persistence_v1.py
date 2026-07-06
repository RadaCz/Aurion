"""BLOK 8 gate: a server restart keeps the player's world and the customer order.

Writes state, stops the process, starts a FRESH process against the same external
workdir, and reads the state back. Marked slow_io/e2e (starts real servers).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

pytestmark = [pytest.mark.gate, pytest.mark.e2e, pytest.mark.slow_io]


def test_restart_persistence_pass() -> None:
    from tools.online_restart_persistence_v1 import run_contract

    with tempfile.TemporaryDirectory() as td:
        doc = run_contract(workdir=Path(td) / "wd", report_path=Path(td) / "rp.json")

    assert doc["ok"], f"{doc['verdict']} failed={doc['failed_checks']}"
    assert doc["verdict"] == "ONLINE_RESTART_PERSISTENCE_PASS"
