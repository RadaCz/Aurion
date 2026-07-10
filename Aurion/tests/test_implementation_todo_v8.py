"""IMPLEMENTATION_TODO_v8 static contracts — GF1 through DOC1."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB

ROOT = Path(__file__).resolve().parents[1]
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO_v8.md"
ROADMAP = ROOT / "docs" / "product" / "ROADMAP.md"
SCOPE = ROOT / "docs" / "product" / "CURRENT_SCOPE.md"
PLAYTEST = ROOT / "reports" / "playtests" / "HUMAN_PLAYTEST_15MIN_V669.md"
VILLAGE = WEB / "js" / "village.js"
WORLD = WEB / "js" / "world.js"
ARMY = WEB / "js" / "army.js"
COACH = WEB / "js" / "coach.js"
PLAY = WEB / "play.html"
CSS = WEB / "play.css"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_gf1_illustrated_field_slots():
    village = _read(VILLAGE)
    css = _read(CSS)
    assert "fieldIllustrationSvg" in village
    assert "field-art" in village
    assert 'data-field-type="' in village
    assert ".field-art-lumberyard" in css or ".field-art" in css
    assert ".field-lv-badge" in css
    for fid in ("lumberyard", "clay_pit", "iron_mine", "crop_field"):
        assert fid in village


def test_gf2_landscape_backdrop():
    village = _read(VILLAGE)
    css = _read(CSS)
    assert "renderLandscapeBackdrop" in village
    assert "landscape-backdrop" in village
    assert ".landscape-sky" in css
    assert ".landscape-hills" in css
    assert ".landscape-grass" in css
    assert ".landscape-vignette" in css


def test_gf3_field_hover_tooltip():
    village = _read(VILLAGE)
    css = _read(CSS)
    # GPR Commit B: the field hover tooltip is now the unified parcel-tip (name +
    # production + cost on hover/selected); the retired .field-tooltip class stays
    # in play.css. Intent (production on hover) is preserved, not weakened.
    assert "parcel-tip" in village
    assert "fieldProdRate" in village
    assert "village.fieldProdTooltip" in _read(EN)
    assert ".field-tooltip" in css
    assert ".field-ring-slot:hover" in css


def test_gf4_village_gate_enter():
    # v718 (owner brief): the enter-gate button switched views — with the
    # merged single screen there is nothing to enter, so it is retired with
    # its copy. Its intent (the interior is always reachable) is now
    # trivially true: the interior is always on screen.
    village = _read(VILLAGE)
    assert "renderVillageGateButton" not in village
    assert "village-gate-enter" not in village
    assert "renderMergedVillageView" in village
    assert "village.enterVillage" not in _read(EN)
    assert "village.enterVillage" not in _read(CS)


def test_gi1_interior_platform_towers():
    village = _read(VILLAGE)
    css = _read(CSS)
    assert "interior-platform" in village
    assert "interior-tower" in village
    assert ".interior-platform" in css
    assert ".interior-tower-nw" in css


def test_gi2_interior_building_art():
    village = _read(VILLAGE)
    css = _read(CSS)
    assert "interiorBuildingArt" in village
    assert "useInteriorArt" in village
    assert ".interior-building-art" in css


def test_gi3_scaffold_overlay():
    village = _read(VILLAGE)
    css = _read(CSS)
    assert "scaffold-overlay" in village
    assert "building-scaffold" in village
    assert ".scaffold-overlay" in css


def test_gi4_cobblestone_paths():
    village = _read(VILLAGE)
    assert "cobble-pattern" in village
    assert 'stroke","url(#cobble-pattern)' in village.replace(" ", "") or "url(#cobble-pattern)" in village


def test_gm1_map_tile_textures():
    world = _read(WORLD)
    css = _read(CSS)
    assert "terrain-texture-" in world
    assert "water-shimmer" in world
    assert ".terrain-texture-forest" in css
    assert ".water-shimmer" in css


def test_gm2_village_cluster_mini():
    world = _read(WORLD)
    css = _read(CSS)
    assert "villageClusterMiniSvg" in world
    assert "village-cluster-mini" in world
    assert ".village-cluster-mini" in css


def test_gm3_map_pan_tile_elevate():
    world = _read(WORLD)
    css = _read(CSS)
    assert "mapgrid-pan" in world
    assert "tile-elevate" in world
    assert ".mapgrid-pan" in css
    assert ".tile-elevate:hover" in css


def test_gh1_ornate_resource_bar():
    coach = _read(COACH)
    css = _read(CSS)
    assert "res-ornate" in coach
    assert "res-ic-wood" in coach or "res-ic-${r.k}" in coach
    assert ".res-ornate" in css
    assert ".res-ic-wood" in css


def test_gh2_stone_tabs():
    play = _read(PLAY)
    css = _read(CSS)
    assert "tabs-stone" in play
    assert ".tabs-stone .tab" in css


def test_gh3_hero_portrait_ornate():
    coach = _read(COACH)
    css = _read(CSS)
    assert "hero-portrait-ring-gold" in coach
    assert ".hero-portrait-ring-gold" in css


def test_ga1_army_parchment_cards():
    army = _read(ARMY)
    css = _read(CSS)
    assert "army-card-parchment" in army
    assert ".army-card-parchment" in css


def test_ga2_parchment_rails():
    play = _read(PLAY)
    css = _read(CSS)
    assert "parchment-rail" in play
    assert ".parchment-rail" in css


def test_gp1_view_transitions():
    css = _read(CSS)
    assert "viewFadeIn" in css
    assert ".travian-stage" in css


def test_gp2_ambient_motes():
    village = _read(VILLAGE)
    css = _read(CSS)
    assert "ambient-motes" in village
    assert ".ambient-motes" in css
    assert "grassSway" in css


def test_gp3_serif_typography():
    css = _read(CSS)
    assert "typo-premium" in css
    assert "Georgia" in css


def test_pt1_playtest_v8_visual_criteria():
    pt = _read(PLAYTEST)
    assert "v8" in pt.lower() or "beats travian" in pt.lower() or "field-art" in pt.lower()


def test_doc1_v8_todo_and_scope_pointer():
    todo = _read(TODO)
    scope = _read(SCOPE)
    roadmap = _read(ROADMAP)
    assert "GF1" in todo and "GI1" in todo and "V9-W1" in todo
    assert "IMPLEMENTATION_TODO_v8" in scope
    assert "v8" in roadmap.lower() or "IMPLEMENTATION_TODO v8" in roadmap
