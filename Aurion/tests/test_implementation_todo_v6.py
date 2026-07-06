"""IMPLEMENTATION_TODO_v6 static contracts — FIX1 through DOC1."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB

ROOT = Path(__file__).resolve().parents[1]
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO_v6.md"
ROADMAP = ROOT / "docs" / "product" / "ROADMAP.md"
SCOPE = ROOT / "docs" / "product" / "CURRENT_SCOPE.md"
PLAYTEST = ROOT / "reports" / "playtests" / "HUMAN_PLAYTEST_15MIN_V669.md"
QUESTS = WEB / "js" / "quests.js"
RESEARCH = WEB / "js" / "research.js"
VILLAGE = WEB / "js" / "village.js"
WORLD = WEB / "js" / "world.js"
COACH = WEB / "js" / "coach.js"
RAILS = WEB / "js" / "shell_rails.js"
ARMY = WEB / "js" / "army.js"
CSS = WEB / "play.css"
HTML = WEB / "play.html"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_fix1_quest_claim_body_quest_id():
    src = _read(QUESTS)
    assert '"/api/game/quests/claim"' in src or "'/api/game/quests/claim'" in src
    assert "quest_id" in src
    assert "/api/game/quests/claim?id=" not in src


def test_res1_research_panel_tree_rows_and_progress():
    research = _read(RESEARCH)
    css = _read(CSS)
    assert "researchHasContent" in research
    assert "renderResearchTreeRows" in research
    assert 'data-testid="research-tree-rows"' in research
    assert 'data-testid="research-progress-bar"' in research
    assert "research-tree-row" in css
    assert "research-progress-track" in css
    en = _read(EN)
    cs = _read(CS)
    assert "research.progressPct" in en and "research.progressPct" in cs


def test_res2_research_chip_opens_panel():
    village = _read(VILLAGE)
    research = _read(RESEARCH)
    assert "openResearchPanel" in research
    assert "research-chip-open" in village or "openResearchPanel()" in village
    assert 'id="village-research-panel"' in research
    assert "village.researchChipReady" in _read(EN)


def test_vil1_isometric_depth_css_and_hq():
    css = _read(CSS)
    village = _read(VILLAGE)
    assert ".isoRing-fields" in css
    assert ".isoRing-center" in css
    assert ".isoBld.isoHq" in css
    assert "isoHq" in village
    assert "slot-ring" in village


def test_vil2_building_silhouette_classes():
    css = _read(CSS)
    village = _read(VILLAGE)
    assert ".bld-sil-farm" in css
    assert ".bld-sil-hq" in css
    assert "bld-sil-" in village


def test_map1_tile_borders_shields_legend():
    world = _read(WORLD)
    css = _read(CSS)
    assert "tile-bordered" in world
    assert "enemy-shield" in world
    assert "map.legendEnemy" in world
    assert ".tile-bordered" in css
    assert ".enemy-shield" in css


def test_map2_biome_v6_patterns():
    css = _read(CSS)
    assert "biome-var-3" in css
    assert "terrain-forest.biome-var-3" in css or "terrain-plains.biome-var-3" in css


def test_hud1_compact_resource_pills():
    coach = _read(COACH)
    css = _read(CSS)
    assert "res-compact" in coach
    assert "res-storage-bar" in coach
    assert ".res-compact" in css
    assert "res-prod-arrow" in css


def test_hud2_slim_collapsible_rails():
    rails = _read(RAILS)
    html = _read(HTML)
    css = _read(CSS)
    assert "toggleRailSection" in rails
    assert "rail-section-collapsible" in rails
    assert "rail-slim" in html
    assert ".rail-slim" in css
    assert "mafia-choice-card" in rails


def test_mech1_gear_roles_mafia_cards_hero_banner():
    army = _read(ARMY)
    rails = _read(RAILS)
    css = _read(CSS)
    assert "gear-role-chip" in army
    assert "mafia-choice-card" in rails
    assert "hero-awaken-banner" in army
    assert ".gear-role-chip" in css
    assert ".hero-awaken-banner" in css


def test_typo1_premium_panel_headers():
    css = _read(CSS)
    research = _read(RESEARCH)
    assert ".panelhead-v6" in css
    assert "panelhead-v6" in research


def test_pt1_playtest_checklist_v6():
    pt = _read(PLAYTEST)
    assert "v6" in pt.lower() or "isoHq" in pt.lower() or "research-tree-rows" in pt.lower()
    assert "enemy-shield" in pt.lower() or "res-compact" in pt.lower()


def test_doc1_v6_todo_and_scope_pointer():
    todo = _read(TODO)
    scope = _read(SCOPE)
    roadmap = _read(ROADMAP)
    assert "FIX1" in todo and "VIL1" in todo and "RES1" in todo
    assert "IMPLEMENTATION_TODO_v6" in scope
    assert "v6" in roadmap.lower() or "IMPLEMENTATION_TODO v6" in roadmap
