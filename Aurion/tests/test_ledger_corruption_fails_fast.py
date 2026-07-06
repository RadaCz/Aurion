from __future__ import annotations

from pathlib import Path
import tempfile

import pytest

from game.mvp.ledger import project_balance, LedgerCorruptionError


def test_ledger_corruption_raises() -> None:
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        (wd / "ledger.jsonl").write_text("{not-json}\n", encoding="utf-8")
        with pytest.raises(LedgerCorruptionError):
            project_balance(str(wd), "p1")
