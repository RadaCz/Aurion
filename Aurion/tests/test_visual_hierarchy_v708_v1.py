"""v708 — visual hierarchy: semantic colors, field cards, task stack."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI_CSS = (ROOT / "aurion_web" / "play-travian-ui.css").read_text(encoding="utf-8")
VILLAGE = (ROOT / "aurion_web" / "js" / "village.js").read_text(encoding="utf-8")
TASK = (ROOT / "aurion_web" / "js" / "taskmaster_dock.js").read_text(encoding="utf-8")
EN = (ROOT / "aurion_web" / "i18n" / "en.js").read_text(encoding="utf-8")


def test_semantic_ui_colors_defined():
    assert "--ui-action:" in UI_CSS
    assert "--ui-ok:" in UI_CSS
    assert "--ui-danger:" in UI_CSS
    assert "--ui-info:" in UI_CSS
    assert "--ui-locked:" in UI_CSS


def test_field_card_label_on_ring_slots():
    assert "fieldSlotLabelHtml" in VILLAGE
    assert "field-card-label" in VILLAGE
    assert "field-build-cost" in VILLAGE
    assert "/tick" in VILLAGE


def test_field_card_label_always_visible_css():
    assert ".field-ring-slot .field-card-label" in UI_CSS
    assert "opacity:1!important" in UI_CSS


def test_taskmaster_four_line_stack():
    assert "taskmasterActionStackHtml" in TASK or "playerActionStackHtml" in TASK
    assert "task-claim-link" in TASK
    assert "task-claim-secondary" not in TASK
    assert "taskmasterEffectivePrimary" in TASK


def test_taskmaster_cost_time_result_i18n():
    assert "taskmaster.costLabel" in EN
    assert "taskmaster.timeLabel" in EN
    assert "taskmaster.resultLabel" in EN
    assert "village.buildShort" in EN
    assert "village.costLabel" in EN


def test_next_action_chip_hidden_when_taskmaster_active():
    assert "#nextActionChip" in UI_CSS
    assert "display:none!important" in UI_CSS
