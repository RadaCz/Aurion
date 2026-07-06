"""Portal player-start contract.

A player starts by CLICKING (Play Now -> autostart), not by running a server.
The old dev quick-start (python ... service.py, port 8098) was a dev-leak on a
player-facing landing and has been removed; this locks the player-first start and
guards against the dev-leaks coming back.
"""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_HTML = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")

# Things a player / Studio customer must NOT see on the landing.
_DEV_LEAKS = ("service.py", "RUN_AURION_PRODUCT_DEMO", "reports/product_demo",
              "8098", "8080", "for reviewers")


def test_portal_player_start_is_play_now_v1():
    assert "Play Now" in _HTML
    assert "/game/?autostart=1" in _HTML


def test_portal_has_studio_entry_v1():
    assert "/studio/" in _HTML and "Studio" in _HTML


def test_portal_landing_has_no_dev_leaks_v1():
    found = [s for s in _DEV_LEAKS if s in _HTML]
    assert found == [], f"dev/internal leak on player landing: {found}"


def test_portal_has_multiple_list_items_v1():
    assert _HTML.count("<li>") >= 3
