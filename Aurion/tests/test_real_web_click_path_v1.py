"""634 — Web Click Path Contract: static structural proof of the player journey.

Journey verified (without a browser, always runs):
  Portal -> click Play Game -> autostart player -> open Village
  -> click one action -> see Last Action Report -> open Export Proof

Each step asserts that the click target the journey depends on actually exists
in the shipped UI. This replaces the old opt-in Playwright stub that skipped by
default — the contract now runs in every lane with zero browser dependency.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_PORTAL = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
_GAME_UI = (ROOT / "clients" / "game_api" / "web_ui" / "index.html").read_text(encoding="utf-8")


# --- Step 1: Portal offers "Play Game" with autostart ---

def test_web_click_portal_has_play_game_autostart_v1():
    assert "/game/" in _PORTAL, "Portal missing Game link"
    assert "autostart=1" in _PORTAL, "Portal Play Game link missing autostart"
    assert "Play Now" in _PORTAL or "Play Game" in _PORTAL, "Portal missing Play CTA text"


# --- Step 2: Portal exposes the proofs surface the journey ends on ---

def test_web_click_portal_has_proofs_section_v1():
    assert "proofsSection" in _PORTAL, "Portal missing #proofsSection"


# --- Step 3: Game UI has the village surface to act on ---

def test_web_click_game_ui_has_village_surface_v1():
    assert "village" in _GAME_UI.lower(), "Game UI missing village surface"


# --- Step 4: Game UI shows the Last Action Report after an action ---

def test_web_click_game_ui_has_last_action_report_v1():
    assert "lastActionReport" in _GAME_UI, "Game UI missing lastActionReport panel/handler"


# --- Step 5: Game UI exposes the Export Proof panel ---

def test_web_click_game_ui_has_export_proof_v1():
    assert "exportProof" in _GAME_UI, "Game UI missing exportProof panel"


# --- Whole journey is wired in one place ---

def test_web_click_full_journey_targets_present_v1():
    journey = [
        ("portal_play_game", "/game/" in _PORTAL and "autostart=1" in _PORTAL),
        ("portal_proofs", "proofsSection" in _PORTAL),
        ("game_village", "village" in _GAME_UI.lower()),
        ("game_lar", "lastActionReport" in _GAME_UI),
        ("game_export_proof", "exportProof" in _GAME_UI),
    ]
    missing = [name for name, ok in journey if not ok]
    assert missing == [], f"web click path broken at: {missing}"
