"""Kingdoms UI pass v691 — no SFX, HUD fix, warm map/village."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_sfx_disabled():
    juice = _read("js/juice.js")
    shell = _read("js/shell.js")
    assert "sfxEnabled" in juice
    assert "localStorage" in juice and "aurion.sfx" in juice
    assert "playSfx(\"tick\")" not in juice
    assert "AudioContext" not in shell
    assert "function playSfx" in juice
    assert "function playGameSfx" in shell


def test_hud_toprow_flex():
    css = _read("aurion-shell.css")
    assert "aurion-hud #topRow" in css
    assert "display:flex" in css
    assert "#localeSwitch" in css
    assert "display:none" in css


def test_map_kingdoms_styles():
    css = _read("aurion-shell.css")
    world = _read("js/world.js")
    assert "map-filter-bar" in css
    assert "flex-direction:row" in css
    assert "fog-kingdoms" in css
    assert "map-cell-void" in css
    assert "fields_bg.svg" in css
    assert "fog-kingdoms" in world
    assert "map-cell-void" in world


def test_village_kingdoms_fields():
    css = _read("aurion-shell.css")
    assert "field-art-asset" in css
    assert "72px" in css
    assert "village-gate-btn" in css
    assert "isoRing-fields" in css


def test_version_v691():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "v708"
    assert "v708" in _read("play.html") or "v706" in _read("play.html")
    assert (ROOT / "versions" / "archive" / "AURION_VERSION_V679.txt").is_file()
