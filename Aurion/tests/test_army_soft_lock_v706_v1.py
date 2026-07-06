"""Army tab soft-locks during early economy loop."""

from __future__ import annotations

from pathlib import Path

ARMY = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "army.js").read_text(encoding="utf-8")


def test_army_soft_lock_helpers():
    assert "function armyShouldBeSoftLocked()" in ARMY
    assert "function renderArmyComingSoon()" in ARMY
    assert "armyShouldBeSoftLocked()" in ARMY


def test_army_soft_lock_cta_back_to_village():
    assert "army-soft-lock-cta" in ARMY
    assert "switchTab('village')" in ARMY
    assert "armyUnlockPathHtml" in ARMY
    assert "army-scene-locked" in ARMY
