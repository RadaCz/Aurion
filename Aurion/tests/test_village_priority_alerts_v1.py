"""v713 slice 5 — priority alert strip + army/hero status chips.

Brief anchor corrected: renderEconomyPressureBanner renders only in the
legacy (non-fullscreen) village panel, so the priority strip is a new
renderVillagePriorityAlerts() mounted in the fullscreen scene. Contract:
  - at most 3 alerts, priority-ordered, incoming (real hostile travel,
    computed ETA) always outranks the rest;
  - every alert has a REAL trigger read from status (net food deficit,
    storage at 100%, idle builders, idle army) and a click that leads to
    the fix — no decorative alerts;
  - the identity strip gains army (home/marching/training) and hero
    (home/expedition) status chips plus a wall chip, all from existing
    aggregates.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _alerts_fn() -> str:
    js = _read("js/village.js")
    return js.split("function renderVillagePriorityAlerts", 1)[1].split(
        "\nfunction ", 1)[0]


def test_alert_strip_mounted_in_fullscreen_scene():
    js = _read("js/village.js")
    assert "renderVillagePriorityAlerts" in js
    full = js.split("const idStrip=renderVillageIdentityStrip()", 1)[1][:1200]
    assert "renderVillagePriorityAlerts()" in full, \
        "the strip belongs to the fullscreen scene, not the legacy panel"


def test_alerts_capped_and_priority_ordered():
    fn = _alerts_fn()
    assert "slice(0,3)" in fn.replace(" ", ""), "max 3 alerts"
    assert fn.index("va-incoming") < fn.index("va-food") < fn.index("va-storage"), \
        "incoming > food deficit > storage full ordering"


def test_alerts_have_real_triggers_and_eta():
    fn = _alerts_fn()
    assert "isHostileTravel" in fn and "travelEtaTicks" in fn, \
        "incoming = real hostile travel with computed ETA"
    assert "troop_upkeep" in fn, "food deficit reads the projected upkeep, not a guess"
    assert "villageStoragePct" in fn, "storage alert reads the real cap aggregate"
    assert "queues" in fn, "builders-idle reads the real build queue"
    assert 'onclick="' not in fn, "no inline onclick in new code"


def test_identity_strip_army_and_hero_chips():
    js = _read("js/village.js")
    strip = js.split("function renderVillageIdentityStrip", 1)[1].split(
        "function renderVillageCommandBar", 1)[0]
    assert "vi-army" in strip and "vi-hero" in strip and "vi-wall" in strip
    assert "active_expeditions" in strip, \
        "hero away = live expedition items, not an invented flag"


def test_alert_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("village.alert.incoming", "village.alert.foodDeficit",
                "village.alert.storageFull", "village.alert.armyReady",
                "village.alert.buildersIdle", "village.identity.army",
                "village.identity.heroHome", "village.identity.heroExpedition",
                "village.identity.wall"):
        assert f'"{key}"' in en, f"{key} missing in en.js (SSOT)"
        assert f'"{key}"' in cs, f"{key} missing in cs.js (mirror)"
