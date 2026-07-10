"""v718 — one village screen: fields and center merged, toggle retired.

The Fields/Village toggle split one village into two scenes the player had
to flip between. The merged scene shows everything at once: HQ dominant in
the middle, the interior buildings on an inner radius, the 18 resource
fields on the outer ring — presentation only, build routing and the
inspector untouched. Contract:
  - renderVillageLayers renders ONE merged scene (no villageView branch);
    both slot sets live in the same scene container;
  - the toggle and the gate button are gone (setVillageView stays as a
    back-compat shim so old callers keep working);
  - every slot carries an always-readable name tag (name only — the corner
    lvtag remains the single level display, per the v710d decision);
  - inspector wiring is untouched: slots still route through
    selectBuildingPlot/buildVillageSlot.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_layers_render_one_merged_scene():
    js = _read("js/village.js")
    fn = js.split("function renderVillageLayers", 1)[1].split("\nfunction ", 1)[0]
    assert "renderMergedVillageView" in fn
    assert 'villageView==="interior"' not in fn.replace(" ", ""), "no more two-scene branch"
    merged = js.split("function renderMergedVillageView", 1)[1].split("\nfunction renderVillageLayers", 1)[0]
    assert "FIELD_RING_SLOTS" in merged, "field slots in the merged scene"
    assert "INTERIOR_RING" in merged, "center buildings in the same scene"
    assert '"hq"' in merged, "HQ anchors the center"
    assert "village-merged-scene" in merged


def test_toggle_and_gate_are_retired():
    js = _read("js/village.js")
    assert "renderVillageViewToggle" not in js, "the two-scene toggle is gone"
    assert "village-gate-enter" not in js, "the enter-gate button lost its purpose"
    assert "function setVillageView" in js, "back-compat shim stays for old callers"


def test_slots_carry_always_readable_name():
    js = _read("js/village.js")
    fn = js.split("function buildVillageSlot", 1)[1].split("\nfunction ", 1)[0]
    assert "slot-name-tag" in fn, "name must be readable without hover"
    flat = fn.replace(" ", "")
    assert 'slot-name-tag">${escHtml(slotName)}</' in flat, \
        "name only — the lvtag stays the single level display (v710d)"


def test_inspector_wiring_untouched():
    js = _read("js/village.js")
    fn = js.split("function buildVillageSlot", 1)[1].split("\nfunction ", 1)[0]
    assert "selectBuildingPlot" in fn


def test_orphan_view_keys_retired():
    for cat in ("i18n/en.js", "i18n/cs.js", "en.js", "cs.js"):
        s = _read(cat)
        assert "village.viewFields" not in s and "village.viewInterior" not in s, \
            f"toggle copy must go with the toggle ({cat})"
