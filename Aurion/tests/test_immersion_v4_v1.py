"""Immersion v4 — HUD diet, map fill, tile modal, reports overlay."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_first_day_checklist_respects_travian_shell():
    js = _read("js/first_day_checklist.js")
    css = _read("play-travian.css")
    assert "isTravianShell()" in js
    assert "el.style.display = \"none\"" in js
    assert "body.game-play #firstDayChecklist" in css
    assert "display:none!important" in css


def test_onboard_banner_hidden_in_game_play():
    js = _read("js/onboard_funnel.js")
    css = _read("play-travian.css")
    assert "isTravianShell()" in js
    assert "body.game-play #onboardBanner" in css


def test_map_tile_bottom_sheet():
    world = _read("js/world.js")
    modal = _read("js/game_modal.js")
    assert "openMapBottomSheet" in modal
    assert "openMapBottomSheet(mapTileModalHtml" in world


def test_map_viewport_fill():
    world = _read("js/world.js")
    css = _read("play-travian.css")
    assert "function mapViewRadius" in world
    assert "height:100%" in css
    assert "grid-auto-rows:1fr" in css
    assert "map-scene-full" in css


def test_reports_scene_tab():
    reports = _read("js/reports.js")
    app = _read("js/app.js")
    css = _read("play-travian-ui.css")
    assert "function renderReports" in reports
    assert "reports-scene-full" in reports
    assert 'if(name==="reports")' in app
    assert "renderReports()" in app
    assert "reports-scene-full" in css


def test_village_polish_v4():
    village = _read("js/village.js")
    css = _read("play-travian.css")
    assert "2.6" in village
    assert "scaffold-overlay" in css
    assert "scaffoldHammer" in css
    svg = _read("assets/scenes/fields_bg.svg")
    assert "hillFar" in svg


def test_version_v674():
    html = _read("play.html")
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    assert "v708" in html or "v706" in html
    assert version == "v708"
    assert (ROOT / "versions" / "archive" / "AURION_VERSION_V677.txt").is_file()
