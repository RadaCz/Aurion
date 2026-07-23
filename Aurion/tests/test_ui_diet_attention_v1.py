"""UI dieta static guards: one attention brain, progressive nav disclosure.

Adopted from orphaned earlier-session work. The original also asserted the Studio CTA was
HARD-hidden (`display:none`) in app.js — that is dropped: the owner's standing decision is to
gate Studio through `vertical_slice.ui_hide` (config-gated, re-enablable), NOT hard-delete it, so
app.js keeps its ui_hide gate and any Studio visibility guard belongs to the UI-diet config slice.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def test_next_action_chip_defers_to_player_flow_primary():
    # One brain: the floating chip must stand down when player_flow already owns a primary CTA.
    src = (WEB / "js" / "next_action_chip.js").read_text(encoding="utf-8")
    assert "flowPrimary" in src
    assert "shouldShowNextActionChip" in src


def test_nav_more_gates_meta_until_first_combat():
    # Progressive disclosure: market / research nav stay hidden until the combat loop is unlocked.
    src = (WEB / "js" / "nav_more.js").read_text(encoding="utf-8")
    assert "first_combat_done" in src or "firstCombat" in src
    assert "navMarketBtn" in src
    assert "navResearchBtn" in src
