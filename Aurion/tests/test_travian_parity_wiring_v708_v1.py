"""v708 Travian parity wiring — phase 2 moat surfaces."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_travian_parity_moat_wiring_v708():
    combat = _read("js/combat.js")
    reports = _read("js/reports.js")
    juice = _read("js/juice.js")
    army = _read("js/army.js")
    world = _read("js/world.js")
    assert "openAttackModal" in combat
    assert "interceptRaidFlowAction" in combat
    assert "reports-scene-hero" in reports
    assert "sfxEnabled" in juice
    assert "hero-paper-doll" in army
    assert "map-season-pressure" in world
    assert "scheduleReplayPromptPoll" in combat
