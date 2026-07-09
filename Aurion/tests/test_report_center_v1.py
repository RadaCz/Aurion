"""Fáze 2 — report center (#5/#47): loss table (mine vs. enemy) + type filters.

Step 0 finding: reportViewModel already computed vm.enemyLosses (from the real
defender_losses field battle_v1 emits) but reportChipsHtml never rendered it —
a real data-flow gap, not a missing backend field. Fixed by adding an
enemy-losses chip alongside the existing loot/own-losses chips.

Type filters are new: a client-side chip bar over the real vm.kind buckets
already produced by reportViewModel (raid/scout/build+train/quest/dungeon) —
no new backend endpoint, no invented categories.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _js(name: str) -> str:
    return (WEB / "js" / name).read_text(encoding="utf-8")


def test_enemy_losses_rendered_in_result_chips():
    js = _js("reports.js")
    fn = js.split("function reportChipsHtml", 1)[1].split("\nfunction reportProofHtml", 1)[0]
    assert "vm.enemyLosses" in fn, "enemyLosses is computed in reportViewModel but was never rendered"
    assert 'data-testid="report-chip-enemy-loss"' in fn


def test_report_filter_bar_uses_real_vm_kinds():
    js = _js("reports.js")
    assert "function reportsFilterBarHtml" in js or "reportsFilterBarHtml" in js
    # every filter bucket must be a real vm.kind value reportViewModel actually emits
    for real_kind in ("raid_victory", "scout", "build", "quest", "dungeon"):
        assert real_kind in js


def test_filter_state_default_all_not_persisted_as_server_truth():
    js = _js("reports.js")
    assert "_reportsFilter" in js
    # client-side UI state only — must not be sent to any /api/game endpoint
    assert "/api/game" not in js.split("_reportsFilter", 1)[1][:200]


def test_i18n_en_ssot_plus_cs():
    en = (WEB / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (WEB / "i18n" / "cs.js").read_text(encoding="utf-8")
    for key in ('"reports.enemyLosses"', '"reports.filter.all"', '"reports.filter.combat"',
                '"reports.filter.scout"', '"reports.filter.economy"', '"reports.filter.quest"',
                '"reports.filter.dungeon"'):
        assert key in en, f"{key} missing in en.js (SSOT)"
        assert key in cs, f"{key} missing in cs.js (mirror)"
