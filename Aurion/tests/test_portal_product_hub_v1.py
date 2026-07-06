"""Portal Product Hub + Screenshot Guide (player-first)."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_PORTAL = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
_GUIDE = ROOT / "reports" / "PORTAL_SCREENSHOT_GUIDE_756.md"


def test_hub_has_play_game_v1():
    assert "/game/" in _PORTAL and "Play Now" in _PORTAL


def test_hub_has_open_studio_v1():
    assert "/studio/" in _PORTAL


def test_hub_has_no_dev_demo_command_v1():
    # The dev "Run Demo" CLI must not appear on the player-facing hub.
    assert "RUN_AURION_PRODUCT_DEMO" not in _PORTAL


def test_hub_has_proofs_v1():
    assert "proofsSection" in _PORTAL or "proofs.html" in _PORTAL


def test_hub_has_known_limitations_v1():
    assert "limitationsSection" in _PORTAL


def test_hub_links_status_surface_v1():
    # Reviewer evidence lives behind Status, reachable but not on the landing.
    assert "/status/" in _PORTAL


def test_screenshot_guide_exists_v1():
    assert _GUIDE.exists()


def test_screenshot_guide_lists_surfaces_v1():
    text = _GUIDE.read_text(encoding="utf-8").lower()
    for kw in ("portal", "receipt", "proof", "known limitations"):
        assert kw in text, f"screenshot guide missing {kw!r}"
