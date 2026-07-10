"""IMPLEMENTATION_TODO_v7 static contracts — VIEW1 through DOC1."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB

ROOT = Path(__file__).resolve().parents[1]
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO_v7.md"
ROADMAP = ROOT / "docs" / "product" / "ROADMAP.md"
SCOPE = ROOT / "docs" / "product" / "CURRENT_SCOPE.md"
PLAYTEST = ROOT / "reports" / "playtests" / "HUMAN_PLAYTEST_15MIN_V669.md"
VILLAGE = WEB / "js" / "village.js"
WORLD = WEB / "js" / "world.js"
ARMY = WEB / "js" / "army.js"
COACH = WEB / "js" / "coach.js"
RAILS = WEB / "js" / "shell_rails.js"
CSS = WEB / "play.css"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"
STORE = WEB / "js" / "store.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_view1_village_subview_toggle():
    # v718 (owner brief): the Fields/Village toggle is RETIRED — one merged
    # screen shows both slot sets at once. setVillageView survives as a
    # back-compat shim; the toggle renderer and its copy are gone for good.
    village = _read(VILLAGE)
    store = _read(STORE)
    en = _read(EN)
    cs = _read(CS)
    assert "villageView" in store
    assert "setVillageView" in village
    assert "renderVillageViewToggle" not in village
    assert "renderMergedVillageView" in village
    assert "village.viewFields" not in en and "village.viewInterior" not in en
    assert "village.viewFields" not in cs and "village.viewInterior" not in cs


def test_view2_fields_ring_18_slots():
    village = _read(VILLAGE)
    css = _read(CSS)
    assert "FIELD_RING_SLOTS" in village and "18" in village
    assert "village-merged-scene" in village  # v718: fields live on the merged scene
    assert "field-slot-" in village
    assert "polarPos" in village
    assert ".travian-fields-ring" in css or ".field-ring-slot" in css


def test_view3_interior_paths_walls():
    village = _read(VILLAGE)
    css = _read(CSS)
    assert "village-merged-scene" in village  # v718: interior lives on the merged scene
    assert "interior-paths" in village
    assert "village-interior-walls" in village
    assert ".interior-walls" in css
    assert ".interior-path" in css
    assert "isoHq" in village


def test_view4_map_coords_pipe_format():
    world = _read(WORLD)
    css = _read(CSS)
    en = _read(EN)
    assert "formatMapCoords" in world
    assert "map.coordsPipe" in en
    assert "tile-coord" in world
    assert "map-tile-coord" in world
    assert ".tile-coord" in css


def test_view5_map_isometric_and_rulers():
    world = _read(WORLD)
    css = _read(CSS)
    assert "mapgrid-iso" in world
    assert "map-coord-ruler" in world
    assert ".mapgrid-iso" in css
    assert "village-cluster" in world or "home-glyph" in world


def test_hud1_hero_portrait_topbar():
    coach = _read(COACH)
    css = _read(CSS)
    assert "renderHeroPortraitHud" in coach
    assert "hero-portrait-hud" in coach
    assert ".hero-portrait-hud" in css


def test_arm1_unit_silhouettes_train_queue():
    army = _read(ARMY)
    css = _read(CSS)
    assert "renderTrainQueueStrip" in army
    assert "train-queue-strip" in army
    assert "unit-sil" in army
    assert ".unit-sil-militia" in css
    assert ".train-queue-strip" in css


def test_arm2_expedition_panel():
    army = _read(ARMY)
    css = _read(CSS)
    assert "expedition-panel" in army
    assert "army.expeditionTitle" in _read(EN)
    assert ".expedition-panel" in css


def test_res1_lab_cta_interior_slot():
    village = _read(VILLAGE)
    en = _read(EN)
    assert "village-lab-cta-slot" in village
    assert "village.buildLabCta" in en
    assert "hasResearchLab" in village


def test_res2_research_interior_only():
    # v718: no view modes — the research chip renders on the ONE village
    # screen; the lab gate itself (hasResearchLab) is the surviving intent.
    village = _read(VILLAGE)
    assert "hasResearchLab()" in village
    assert "villageResearchChipHtml()" in village


def test_map1_fog_v7_no_peek():
    world = _read(WORLD)
    css = _read(CSS)
    assert "fog-v7" in world
    assert ".fog-v7" in css


def test_map2_oasis_tiles():
    world = _read(WORLD)
    css = _read(CSS)
    assert "isOasisTile" in world
    assert "tile-oasis" in world
    assert ".oasis-glyph" in css


def test_map3_minimap_player_dot():
    world = _read(WORLD)
    css = _read(CSS)
    assert "map-minimap" in world
    assert "map-minimap-dot" in world
    assert ".map-minimap-dot.player" in css


def test_mech1_gear_on_unit_cards():
    army = _read(ARMY)
    assert "unitGearBadgesHtml" in army
    assert "unit-gear-badges" in army


def test_mech2_mafia_illustrated_cards():
    rails = _read(RAILS)
    css = _read(CSS)
    assert "mafia-choice-art" in rails
    assert ".mafia-choice-illustrated" in css


def test_pt1_playtest_checklist_v7():
    pt = _read(PLAYTEST)
    assert "v7" in pt.lower() or "village-fields-ring" in pt.lower()
    assert "village-view-toggle" in pt.lower() or "4-view" in pt.lower()


def test_doc1_v7_todo_and_scope_pointer():
    todo = _read(TODO)
    scope = _read(SCOPE)
    roadmap = _read(ROADMAP)
    assert "VIEW1" in todo and "VIEW2" in todo and "V8-W1" in todo
    assert "IMPLEMENTATION_TODO_v7" in scope
    assert "v7" in roadmap.lower() or "IMPLEMENTATION_TODO v7" in roadmap
