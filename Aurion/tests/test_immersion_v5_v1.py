"""Immersion v5 — game flow: next-action chip, tactic cards, march ETA, auto replay."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_next_action_chip():
    # UI-diet slice C: the floating next-action chip is no longer loaded by play.html — it
    # duplicated the taskmaster goal, and the merged edge panel is the single "what now" surface.
    # The chip code/CSS stay dormant for reversibility.
    js = _read("js/next_action_chip.js")
    css = _read("play-travian.css")
    assert "renderNextActionChip" in js
    assert "next-action-chip" in css
    assert "next_action_chip.js" not in _read("play.html")


def test_tactic_cards_and_assets():
    combat = _read("js/combat.js")
    css = _read("play-travian.css")
    assert "tacticIconHtml" in combat
    assert "tactic-card" in css
    assert (WEB / "assets/ui/tactic_aggressive.svg").is_file()


def test_march_eta_and_replay_flow():
    world = _read("js/world.js")
    combat = _read("js/combat.js")
    css = _read("play-travian.css")
    assert "march-eta-badge" in world
    assert "detectArrivedCombatReplay" in combat
    assert "march-eta-badge" in css
    assert "tileRecommendPulse" in css


def test_version_v675():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "v708"
    assert "v708" in _read("play.html") or "v706" in _read("play.html")
    assert (ROOT / "versions" / "archive" / "AURION_VERSION_V677.txt").is_file()
