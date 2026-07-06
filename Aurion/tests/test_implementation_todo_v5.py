"""IMPLEMENTATION_TODO_v5 static contracts — RES2 through DOC2."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB

ROOT = Path(__file__).resolve().parents[1]
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO_v5.md"
ROADMAP = ROOT / "docs" / "product" / "ROADMAP.md"
SCOPE = ROOT / "docs" / "product" / "CURRENT_SCOPE.md"
PLAYTEST = ROOT / "reports" / "playtests" / "HUMAN_PLAYTEST_15MIN_V669.md"
ARMY = WEB / "js" / "army.js"
RESEARCH = WEB / "js" / "research.js"
RAILS = WEB / "js" / "shell_rails.js"
WORLD = WEB / "js" / "world.js"
CSS = WEB / "play.css"
RES_SURF = ROOT / "game" / "mvp" / "research_surface_v1.py"
MAFIA = ROOT / "game" / "mvp" / "mafia_surface_v1.py"
STATUS = ROOT / "game" / "mvp" / "status_cli.py"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_res2_research_tree_graph_and_backend():
    res = _read(RES_SURF)
    research = _read(RESEARCH)
    status = _read(STATUS)
    assert "_tech_depth" in res
    assert '"tree"' in res
    assert "renderResearchGraph" in research
    assert 'data-testid="research-tree-graph"' in research
    assert 'data-testid="research-graph-node"' in research
    assert 'data-testid="research-prereq-chips"' in research
    assert "build_research_surface" in status
    en = _read(EN)
    cs = _read(CS)
    assert "research.treeTitle" in en and "research.treeTitle" in cs
    assert "research.industry_2" in en and "research.industry_2" in cs


def test_maf2_mafia_branch_launch_commands():
    mafia = _read(MAFIA)
    rails = _read(RAILS)
    assert "suggested_target_village_id" in mafia
    assert "launchMafiaOp" in rails
    assert "MAFIA_CMD_TYPES" in rails
    assert "mafia-branch-launch" in rails
    assert '"/api/game/command"' in rails
    assert "villages_doc" in _read(STATUS)
    en = _read(EN)
    cs = _read(CS)
    assert "mafia.launchSent" in en and "mafia.launchSent" in cs
    assert "mafia.needTarget" in en and "mafia.needTarget" in cs


def test_map1_biome_variation_on_tiles():
    world = _read(WORLD)
    css = _read(CSS)
    assert "biome-var-" in world
    assert "dataset.biome" in world
    assert ".tile.terrain-plains.biome-var-" in css or ".tile.biome-var-" in css


def test_hero2_spell_progress_strip():
    army = _read(ARMY)
    assert "heroSpellProgressHtml" in army
    assert 'data-testid="hero-spell-progress"' in army
    assert "army.heroXpLabel" in _read(EN)
    assert "army.heroProgressMaster" in _read(CS)


def test_vis5_css_polish_contracts():
    css = _read(CSS)
    assert ".research-tree-graph" in css
    assert ".hero-spell-progress" in css
    assert ".hero-spell-dot" in css


def test_pt2_playtest_checklist_v5_surfaces():
    pt = _read(PLAYTEST)
    assert "v5" in pt.lower() or "research-tree-graph" in pt.lower()
    assert "mafia-branch-launch" in pt.lower() or "shadow op launch" in pt.lower()
    assert "biome" in pt.lower() or "hero-spell-progress" in pt.lower()


def test_doc2_v5_todo_and_scope_pointer():
    todo = _read(TODO)
    scope = _read(SCOPE)
    roadmap = _read(ROADMAP)
    assert "RES2" in todo and "MAF2" in todo
    assert "IMPLEMENTATION_TODO_v5" in scope
    assert "v5" in roadmap.lower() or "IMPLEMENTATION_TODO v5" in roadmap
