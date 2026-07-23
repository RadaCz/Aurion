"""IMPLEMENTATION_TODO v8b static contracts — LAY* layout + ONB* onboarding."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB

ROOT = Path(__file__).resolve().parents[1]
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO_v8.md"
SCOPE = ROOT / "docs" / "product" / "CURRENT_SCOPE.md"
PLAYTEST = ROOT / "reports" / "playtests" / "HUMAN_PLAYTEST_15MIN_V669.md"
PLAY = WEB / "play.html"
CSS = WEB / "play.css"
ONBOARD_PLAY = WEB / "js" / "onboard_play.js"
FIRST_DAY = WEB / "js" / "first_day_checklist.js"
SHELL_RAILS = WEB / "js" / "shell_rails.js"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"
RUN_DEV = ROOT / "tools" / "run_dev_tests_v1.py"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_lay1_game_shell_rail_collapse():
    play = _read(PLAY)
    css = _read(CSS)
    assert "rail-collapse-default" in play
    assert "rail-icon-strip" in play
    assert "game-canvas" in play
    assert ".game-shell.rail-collapse-default" in css
    assert ".rail-icon-strip" in css


def test_lay2_travian_nav_under_hud():
    play = _read(PLAY)
    css = _read(CSS)
    assert "game-nav-bar" in play
    assert 'id="tabs"' in play
    assert "game-nav-tabs" in play
    assert ".game-nav-bar" in css
    assert ".game-canvas-panel" in css


def test_lay3_1280px_shell_constraints():
    """Desktop shell layout intent — UI-diet slice D deliberately supersedes the v8b 3-column split.

    v8b encoded "the scene must dominate" as a 3-column grid (scene >=64%, side rails <=18%).
    Slice D takes that SAME intent to 100%: .game-shell is ONE 1fr column, so the scene fills the
    whole stage and the (display:none) side rails reserve no track. Recorded here so the decision
    is superseded openly, not silently — this guard now pins the single-column layout instead.
    """
    css = _read(CSS)
    # the shell collapses to one full-width column (base rule + every desktop layer)
    assert "grid-template-columns:1fr" in css
    # the v8b 3-column split must not come back
    assert "minmax(64%,1fr)" not in css
    assert "minmax(0,22%)" not in css
    assert "minmax(0,19%)" not in css


def test_lay4_inspector_panel():
    play = _read(PLAY)
    rails = _read(SHELL_RAILS)
    css = _read(CSS)
    assert "inspector-panel" in play
    assert "inspector-panel-body" in play
    assert "renderInspectorPanel" in rails
    assert ".inspector-panel" in css


def test_lay5_season_canonical_hud():
    play = _read(PLAY)
    coach = _read(ROOT / "aurion_web" / "js" / "coach.js")
    rails = _read(SHELL_RAILS)
    assert "season-hud-pill" in play
    assert "renderSeasonHudPill" in coach
    assert "compactSeasonStripHtml()" not in rails.split("renderInspectorPanel")[1]


def test_lay6_floating_view_toggle_pill():
    # v718 (owner brief): the Fields/Village toggle is retired — the merged
    # single screen replaced it, so the floating pill must stay gone.
    village = _read(ROOT / "aurion_web" / "js" / "village.js")
    assert 'el("div","village-view-dock")' not in village
    assert "renderMergedVillageView" in village


def test_onb1_onboard_overlay_hook():
    play = _read(PLAY)
    js = _read(ONBOARD_PLAY)
    css = _read(CSS)
    assert 'data-testid="onboard-overlay"' in play
    assert 'ONBOARD_STEP_KEY = "aurion_onboard_step"' in js
    assert 'dataset.testid = "onboard-step-"' in js or "onboard-step-" in js
    assert ".onboard-overlay" in css


def test_onb2_portal_funnel_sync():
    onboard_html = _read(WEB / "onboard.html")
    funnel = _read(WEB / "js" / "onboard_funnel.js")
    play_js = _read(ONBOARD_PLAY)
    assert "play.html?onboard=1" in onboard_html
    assert "onboard=1" in funnel
    assert "onboardSetStep(1)" in play_js or 'onboard") === "1"' in play_js


def test_onb3_first_day_checklist():
    play = _read(PLAY)
    js = _read(FIRST_DAY)
    css = _read(CSS)
    assert 'data-testid="first-day-checklist"' in play
    assert "renderFirstDayChecklist" in js
    assert "first-day-progress" in js
    assert ".first-day-checklist" in css


def test_onb4_empty_state_ctas():
    rails = _read(SHELL_RAILS)
    army = _read(ROOT / "aurion_web" / "js" / "army.js")
    reports = _read(ROOT / "aurion_web" / "js" / "reports.js")
    css = _read(CSS)
    assert "empty-state-illus" in rails
    assert "build-queue-empty" in rails
    assert "army-locked-empty" in army
    assert "empty-state-illus" in reports
    assert ".empty-state-cta" in css


def test_onb5_onboard_i18n_en_cs():
    en = _read(EN)
    cs = _read(CS)
    for key in (
        "onboard.step1",
        "onboard.step5",
        "firstDay.title",
        "empty.queueCta",
        "empty.armyLockedCta",
    ):
        assert key in en, key
        assert key in cs, key


def test_doc_v8b_sections_marked():
    todo = _read(TODO)
    scope = _read(SCOPE)
    assert "LAY1" in todo and "ONB1" in todo
    assert "v8b" in todo.lower() or "Layout + onboarding" in todo
    # CURRENT_SCOPE tracks the live product version, not historical v8b wording.
    # Keep this guard on the player-facing contract that v8b established.
    assert "aurion_web/play.html" in scope
    assert "onboard overlay" in scope.lower()


def test_pt_onboarding_playtest_rows():
    pt = _read(PLAYTEST)
    assert "onboard-step" in pt.lower() or "onboard overlay" in pt.lower() or "first-day-checklist" in pt


def test_dev_lane_includes_v8b_tests():
    run_dev = _read(RUN_DEV)
    assert "test_implementation_todo_v8b_layout_onboard.py" in run_dev
