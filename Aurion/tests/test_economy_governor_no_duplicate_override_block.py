from __future__ import annotations

from pathlib import Path


def test_economy_governor_storage_tax_override_block_not_duplicated() -> None:
    p = Path(__file__).resolve().parents[1] / "game" / "mvp" / "economy_governor.py"
    txt = p.read_text(encoding="utf-8")
    marker = 'if isinstance(taxes_rs, dict) and "storage_tax_milli" in taxes_rs:'
    assert txt.count(marker) == 1
