from __future__ import annotations

from pathlib import Path


def test_production_engine_no_broad_except_guard_v1() -> None:
    p = Path(__file__).parent.parent / "game" / "mvp" / "production_engine.py"
    txt = p.read_text(encoding="utf-8")
    assert "except Exception" not in txt
    assert "except:" not in txt
