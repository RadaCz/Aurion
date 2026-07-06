from __future__ import annotations

from pathlib import Path


def test_verify_nightly_includes_phase2_1_npc_only_loop() -> None:
    txt = Path("verify.py").read_text(encoding="utf-8")
    assert "tools.phase2_1_npc_only_loop" in txt
