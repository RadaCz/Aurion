"""Travian shell v706 — scene-first layout contracts."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB, play_client_bundle, play_client_js

ROOT = Path(__file__).resolve().parents[1]
PLAY = play_client_bundle()
JS = play_client_js()


def test_reports_tab_renders_scene_not_modal():
    app = (WEB / "js" / "app.js").read_text(encoding="utf-8")
    assert "renderReports()" in app
    assert "openReportsModal()" not in app.split("if(name===\"reports\")")[1].split("function switchTab")[0]


def test_travian_edge_panel_and_ui_css():
    html = (WEB / "play.html").read_text(encoding="utf-8")
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    assert "travianEdgePanel" in html
    assert f"play-travian-ui.css?v={version}" in html


def test_map_bottom_sheet_wiring():
    assert "openMapBottomSheet" in JS
    assert "map-bottom-sheet" in PLAY
    assert "map-detail-open" in JS


def test_village_edge_inspector():
    village = (WEB / "js" / "village.js").read_text(encoding="utf-8")
    assert "village-edge-panel" in village


def test_humanize_entity_helpers():
    dom = (WEB / "js" / "dom.js").read_text(encoding="utf-8")
    assert "formatDisplayName" in dom
    assert "humanizeEntityText" in dom


def test_map_pan_persist_state():
    mi = (WEB / "js" / "map_interact.js").read_text(encoding="utf-8")
    assert "S._mapScale" in mi
    assert "S._mapUserPanned" in mi


def test_assets_use_current_version():
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    assert f"?v={version}" in (WEB / "play.html").read_text(encoding="utf-8")
