"""Travian Shell v2 — static contracts."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_travian_css_and_modal_loaded():
    html = _read("play.html")
    assert "play-travian.css" in html
    assert "play-travian-ui.css" in html
    assert "game_modal.js" in html
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    assert f"?v={version}" in html
    assert 'data-tab="army"' in html
    assert 'data-modal="quests"' in html
    assert "travianEdgePanel" in html


def test_travian_shell_css_rules():
    css = _read("play-travian.css")
    assert "body.game-play #activityRail" in css
    assert "display:none!important" in css
    assert "game-modal-box" in css
    assert "village-scene-full" in css


def test_building_inspector_uses_edge_panel():
    village = _read("js/village.js")
    assert "village-edge-panel" in village
    assert "isTravianShell()" in village
    ui = _read("play-travian-ui.css")
    assert "village-edge-panel" in ui


def test_map_tile_bottom_sheet():
    world = _read("js/world.js")
    modal = _read("js/game_modal.js")
    assert "map-scene-full" in world
    assert "openMapBottomSheet" in modal
    assert "openMapBottomSheet(mapTileModalHtml" in world
    assert "map-tile-modal" in world
    assert "mapTileModalHtml" in world


def test_army_tab_and_fullscreen_scene():
    app = _read("js/app.js")
    assert 'name==="army"' in app
    assert "renderArmy()" in app
    army = _read("js/army.js")
    assert "army-scene-full" in army
    assert "renderRallyHubPanel" in army or "rally_hub" in _read("play.html")


def test_immersion_viewport_scaling():
    village = _read("js/village.js")
    css = _read("play-travian-ui.css")
    assert "villageSceneMetrics" in village
    assert "travian-scene-scaled" in css
    assert "reports-scene-full" in css


def test_quests_market_modals():
    quests = _read("js/quests.js")
    market = _read("js/market.js")
    assert "openQuestsModal" in quests
    assert "openMarketModal" in market
