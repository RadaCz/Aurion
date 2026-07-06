"""Immersion v7 — map pan, replay sprites, spawn overlay, tactics SSOT."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_map_interact():
    js = _read("js/map_interact.js")
    css = _read("play-travian.css")
    world = _read("js/world.js")
    assert "attachMapInteract" in js
    assert "map-reset-view" in css
    assert "attachMapInteract" in world


def test_spawn_register_overlay():
    js = _read("js/spawn_register.js")
    css = _read("play-travian.css")
    app = _read("js/app.js")
    assert "renderSpawnOverlay" in js
    assert "spawn-faction-grid" in css
    assert "renderSpawnOverlay()" in app
    assert "/api/game/register" in js


def test_replay_unit_sprites():
    combat = _read("js/combat.js")
    assert "replayUnitSpriteHtml" in combat
    assert "unit_militia.svg" in combat
    assert (WEB / "assets/ui/unit_militia.svg").is_file()


def test_combat_catalog_from_status():
    combat = _read("js/combat.js")
    assert "combatCatalogFromStatus" in combat
    assert "fromStatus" in combat


def test_version_v691():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "v708"
    assert "v708" in _read("play.html") or "v706" in _read("play.html")
    assert (ROOT / "versions" / "archive" / "AURION_VERSION_V678.txt").is_file()
