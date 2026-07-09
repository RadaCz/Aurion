"""v709 — human clarity closeout guards."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASK = (ROOT / "aurion_web" / "js" / "taskmaster_dock.js").read_text(encoding="utf-8")
COACH = (ROOT / "aurion_web" / "js" / "coach.js").read_text(encoding="utf-8")
EXP = (ROOT / "aurion_web" / "js" / "expedition.js").read_text(encoding="utf-8")
VILLAGE = (ROOT / "aurion_web" / "js" / "village.js").read_text(encoding="utf-8")
BQ = (ROOT / "aurion_web" / "js" / "build_queue_dock.js").read_text(encoding="utf-8")
WORLD = (ROOT / "aurion_web" / "js" / "world.js").read_text(encoding="utf-8")
SHELL = (ROOT / "aurion_web" / "js" / "shell.js").read_text(encoding="utf-8")
UI_CSS = (ROOT / "aurion_web" / "play-travian-ui.css").read_text(encoding="utf-8")
EN = (ROOT / "aurion_web" / "i18n" / "en.js").read_text(encoding="utf-8")
GATE = (ROOT / "docs" / "product" / "TRAVIAN_CORE_FEEL_GATE.md").read_text(encoding="utf-8")


def test_taskmaster_no_claim_secondary_button():
    assert "task-claim-secondary" not in TASK
    assert "task-claim-link" in TASK
    assert "taskmasterShouldShowClaimSecondary" in TASK


def test_taskmaster_blocks_secondary_for_build_actions():
    # Decision updated by the owner's UI audit (2026-07-09, P0 #5): the optional
    # claim link shows WHENEVER it is not the effective CTA itself — rewards sit
    # below the strategic action, they are not hidden during build/train. The
    # old build_/train_ suppression is retired; see test_active_orders_hierarchy_v1.
    assert "claimAct.id!==effective.id" in TASK.replace(" ", "")
    assert 'startsWith("build_")' not in TASK
    assert 'startsWith("train_")' not in TASK


def test_hud_gated_by_kingdom_meta_in_travian_shell():
    assert "shouldShowKingdomMeta" in COACH
    assert "isTravianShell()" in COACH
    assert "shouldShowKingdomMeta" in EXP


def test_quick_build_time_estimate_helpers():
    assert "actionUsesQuickBuild" in VILLAGE
    assert "hasActiveBuildQueue" in VILLAGE
    assert "playerActionStackHtml" in VILLAGE
    assert "taskmaster.buildTimeEstimate" in EN
    assert "buildQueue.instantHint" in EN


def test_build_queue_idle_instant_hint():
    assert "buildQueueIdleHint" in BQ
    assert "buildQueue.instantHint" in BQ


def test_map_bottom_sheet_action_stack():
    assert "map-action-stack" in WORLD
    assert "playerActionStackHtml" in WORLD


def test_shell_claim_hidden_in_travian_shell():
    assert "isTravianShell()" in SHELL
    assert "claim_reward" in SHELL


def test_reward_chip_uses_ui_ok():
    assert ".task-reward-chip" in UI_CSS
    assert "--ui-ok" in UI_CSS


def test_gate_documents_v709_blockers():
    assert "TCF-P0-8" in GATE
    assert "TCF-P0-9" in GATE
    assert "TCF-P0-10" in GATE
