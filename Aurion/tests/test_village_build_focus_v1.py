"""v713 slice 6 — build-queue focus in the village + Active Orders de-dup,
plus research/workshop/gear surfaced as live chips.

Decision (delegated by the owner brief): the village scene owns the build
and train queues — it shows a dominant build-focus panel — while Active
Orders stays the GLOBAL spine (threats, marches, scouts, expeditions) and
drops its build/train rows only while the village scene is active, so the
two surfaces never say the same thing twice on one screen.

The 15-min browser gate's post-build wait moves to the village build-focus
panel (the new truth surface on that scene) with this slice.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_build_focus_panel_reads_real_queue_and_eta():
    js = _read("js/village.js")
    fn = js.split("function renderVillageBuildFocus", 1)[1].split("\nfunction ", 1)[0]
    assert "queues" in fn, "the panel reads the real build queue"
    assert "village-build-focus" in fn
    assert "eta_tick" in fn or "finish_tick" in fn, "finish tick from the queue, never guessed"
    assert 'onclick="' not in fn, "no inline onclick in new code"


def test_build_focus_mounted_in_fullscreen_scene():
    js = _read("js/village.js")
    full = js.split("const idStrip=renderVillageIdentityStrip()", 1)[1][:1600]
    assert "renderVillageBuildFocus()" in full


def test_active_orders_dedup_on_village_scene():
    src = _read("js/active_orders.js")
    fn = src.split("function renderActiveOrders", 1)[1]
    assert 'S.tab==="village"' in fn, \
        "AO must drop village-owned rows (build/train) while the village scene shows them"
    # the global spine survives everywhere: threats, marches, scouts stay unconditional
    assert fn.index("activeOrdersThreatRows") < fn.index('S.tab==="village"')


def test_workshop_and_research_chips_in_command_bar():
    js = _read("js/village.js")
    bar = js.split("function renderVillageCommandBar", 1)[1].split("\nwindow.", 1)[0]
    assert "vcb-workshop" in bar and "squad_gear" in bar, \
        "workshop chip reads the real squad-gear projection"
    assert "vcb-research" in bar, "research state is visible in the village"
    assert "damage_bonus_pct" in bar, "gear score comes from the combat projection"


def test_build_focus_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("village.buildFocus.title", "village.buildFocus.eta",
                "village.workshop.ready", "village.workshop.craftable",
                "village.workshop.missingMat", "village.gearScore"):
        assert f'"{key}"' in en, f"{key} missing in en.js (SSOT)"
        assert f'"{key}"' in cs, f"{key} missing in cs.js (mirror)"
