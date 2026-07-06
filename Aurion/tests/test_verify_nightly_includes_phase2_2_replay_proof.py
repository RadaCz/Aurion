from __future__ import annotations

from pathlib import Path


def test_verify_nightly_includes_phase2_2_replay_proof() -> None:
    txt = Path("verify.py").read_text(encoding="utf-8")
    assert "tools.phase2_2_replay_proof" in txt
