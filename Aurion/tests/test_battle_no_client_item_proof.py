from __future__ import annotations

from pathlib import Path


def test_battle_no_client_item_proof_gate() -> None:
    p = Path(__file__).resolve().parents[1] / "game" / "mvp" / "battle_v1.py"
    txt = p.read_text(encoding="utf-8")
    assert "or (selected_item == requires_item)" not in txt
