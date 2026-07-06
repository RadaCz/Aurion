"""BLOK 9 gate: backup -> restore (into a new dir) -> boot keeps player + order.

Marked slow_io/e2e (starts real servers and copies workdirs).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

pytestmark = [pytest.mark.gate, pytest.mark.e2e, pytest.mark.slow_io]


def test_backup_restore_smoke_pass() -> None:
    from tools.online_backup_restore_smoke_v1 import run_contract

    with tempfile.TemporaryDirectory() as td:
        doc = run_contract(workdir=Path(td) / "wd", report_path=Path(td) / "br.json")

    assert doc["ok"], f"{doc['verdict']} failed={doc['failed_checks']}"
    assert doc["verdict"] == "ONLINE_BACKUP_RESTORE_SMOKE_PASS"
