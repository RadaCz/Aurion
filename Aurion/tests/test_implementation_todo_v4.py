"""IMPLEMENTATION_TODO_v4 static contracts — GEAR1 through DOC1."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB

ROOT = Path(__file__).resolve().parents[1]
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO_v4.md"
ROADMAP = ROOT / "docs" / "product" / "ROADMAP.md"
SCOPE = ROOT / "docs" / "product" / "CURRENT_SCOPE.md"
PLAYTEST = ROOT / "reports" / "playtests" / "HUMAN_PLAYTEST_15MIN_V669.md"
ARMY = WEB / "js" / "army.js"
VILLAGE = WEB / "js" / "village.js"
RESEARCH = WEB / "js" / "research.js"
RAILS = WEB / "js" / "shell_rails.js"
ATTENTION = WEB / "js" / "attention.js"
STATUS = ROOT / "game" / "mvp" / "status_cli.py"
GEAR_SURF = ROOT / "game" / "mvp" / "gear_role_surface_v1.py"
RES_SURF = ROOT / "game" / "mvp" / "research_surface_v1.py"
MAFIA = ROOT / "game" / "mvp" / "mafia_surface_v1.py"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"
PLAY = WEB / "play.html"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_gear1_status_gear_by_role_and_squad_roles():
    status = _read(STATUS)
    gear = _read(GEAR_SURF)
    army = _read(ARMY)
    assert "compute_gear_by_role" in gear
    assert '"gear_by_role"' in status
    assert "gearRoleCountsFromStatus" in army
    assert 'data-testid="squad-gear-roles"' in army


def test_res1_research_surface_and_village_panel():
    res = _read(RES_SURF)
    village = _read(VILLAGE)
    research = _read(RESEARCH)
    status = _read(STATUS)
    assert "build_research_surface" in res
    assert '"research_surface"' in status
    assert "renderResearchPanel" in research
    assert 'dataset.testid="village-research-panel"' in research
    assert "renderResearchPanel" in village or "openResearchPanel" in village
    en = _read(EN)
    cs = _read(CS)
    assert "research.panelTitle" in en and "research.panelTitle" in cs
    assert "research.industry_1" in en and "research.industry_1" in cs


def test_craft1_blueprint_panel_in_army():
    army = _read(ARMY)
    assert "renderCraftSalvagePanel" in army
    assert 'dataset.testid="craft-salvage-panel"' in army
    assert "openGearFlowAction" in army
    en = _read(EN)
    assert "army.blueprintTitle" in en


def test_maf1_mafia_branch_choices_and_rail():
    mafia = _read(MAFIA)
    rails = _read(RAILS)
    assert "branch_choices" in mafia
    assert 'data-testid="mafia-branch-section"' in rails
    assert 'data-testid="mafia-branch-item"' in rails
    en = _read(EN)
    assert "mafia.branchHint" in en


def test_hero1_progress_hint_in_army():
    army = _read(ARMY)
    assert "heroProgressHintHtml" in army
    assert 'data-testid="hero-progress-hint"' in army
    en = _read(EN)
    cs = _read(CS)
    assert "army.heroProgressAwaken" in en and "army.heroProgressAwaken" in cs


def test_i18n1_dao_modal_no_hardcoded_cs():
    attn = _read(ATTENTION)
    assert 't("dao.voteUnavailable")' in attn
    assert 't("dao.close")' in attn
    assert 't("dao.votedYes")' in attn
    assert "Zavřít" not in attn
    assert "Hlas PRO zapsán" not in attn
    assert "DAO hlasování" not in attn


def test_pt1_playtest_checklist_v4_surfaces():
    pt = _read(PLAYTEST)
    assert "v4" in pt.lower() or "research" in pt.lower()
    assert "craft-salvage" in pt.lower() or "blueprint" in pt.lower()
    assert "mafia-branch" in pt.lower() or "shadow" in pt.lower()


def test_doc1_v4_todo_and_scope_pointer():
    todo = _read(TODO)
    scope = _read(SCOPE)
    roadmap = _read(ROADMAP)
    assert "GEAR1" in todo and "RES1" in todo
    assert "IMPLEMENTATION_TODO_v4" in scope
    assert "v4" in roadmap.lower() or "IMPLEMENTATION_TODO v4" in roadmap


def test_play_html_loads_research_js():
    html = _read(PLAY)
    assert "js/research.js" in html
