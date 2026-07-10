"""#42 — the gear before->after loop must be findable, not buried.

Verify-first finding: the transformation preview ("N villagers become
Spearman T1" + squad strength before->after) already exists in
squad_workshop.js — but it sits inside a collapsed Armory <details> drawer
with a generic wrench label, and both entry points that promise it (the
village workshop chip and the building inspector's Arm-villagers CTA) drop
the player on the Army scene with the drawer still CLOSED. The Aurion
unique was implemented and unreachable. Contract:
  - the drawer summary is a live teaser when gear is ready (unit identity
    + per-unit stats from available_gear — real data, no marketing copy);
  - openArmyGearDrawer() switches to Army AND opens the drawer at the
    squad workshop; both entry points route through it;
  - the existing before->after preview is locked as a permanent surface.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_drawer_summary_is_a_live_teaser():
    army = _read("js/army.js")
    assert "gearDrawerTeaser" in army, "the drawer must advertise the transformation"
    drawer = army.split("army-gear-drawer-summary", 1)[1]
    assert "available_gear" in army.split('data-testid="army-gear-drawer"', 1)[0].rsplit("function ", 1)[-1] \
        or "available_gear" in army.split("gearDrawerTeaser", 1)[0].rsplit("function ", 1)[-1], \
        "teaser reads the real squad-gear projection"


def test_open_on_intent_exists_and_is_wired():
    army = _read("js/army.js")
    assert "function openArmyGearDrawer" in army
    fn = army.split("function openArmyGearDrawer", 1)[1].split("\nfunction ", 1)[0]
    assert 'switchTab("army")' in fn
    assert "_openGearDrawer" in fn, "intent flag consumed by renderArmy"
    assert "gearDrawer.open=true" in army.replace(" ", ""), \
        "renderArmy must honor the intent and open the drawer"


def test_both_entry_points_route_to_the_drawer():
    village = _read("js/village.js")
    assert village.count("openArmyGearDrawer") >= 2, \
        "workshop chip + inspector Arm CTA must land on the open drawer"


def test_before_after_preview_is_locked():
    sw = _read("js/squad_workshop.js")
    for marker in ("squad.loadoutBecomes", "squad.strengthBeforeAfter",
                   "squad-ws-result-fig", "gear_delta"):
        assert marker in sw, f"the before->after preview must keep {marker}"


def test_teaser_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("army.gearDrawerTeaser",):
        assert f'"{key}"' in en and f'"{key}"' in cs
