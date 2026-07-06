"""Premium play shell wiring — static contracts (Fáze 1–5)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_play_premium_css_and_scripts_loaded():
    html = _read("play.html")
    assert "play-premium.css" in html
    for mod in ("juice.js", "play_chrome.js", "villagers.js", "notifications.js", "market.js"):
        assert mod in html


def test_premium_js_surface_wiring():
    combat = _read("js/combat.js")
    village = _read("js/village.js")
    world = _read("js/world.js")
    for needle in ("renderTroopMatrix", "tacticCounterHint", "replay-board", "replay-unit-militia"):
        assert needle in combat
    assert "buildingSpriteHtml" in village and "field-art-asset" in village
    assert "renderMapFilterBar" in world and "renderMapMarchLinesSvg" in world


def test_premium_i18n_keys():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("tab.market", "villager.panelTitle", "map.filterEnemies", "market.title", "notif.title"):
        assert key in en
        assert key in cs
