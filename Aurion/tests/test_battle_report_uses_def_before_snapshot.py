from __future__ import annotations

from pathlib import Path


def test_battle_report_uses_def_before_snapshot() -> None:
    p = Path(__file__).resolve().parents[1] / "game" / "mvp" / "tick_runner.py"
    txt = p.read_text(encoding="utf-8")
    assert "def_before" in txt
    assert '"defender_present": def_start' in txt
    assert "def_start = dict(def_before)" in txt
