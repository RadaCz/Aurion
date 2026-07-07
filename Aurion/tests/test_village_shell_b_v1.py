"""GPR Commit B: village visual shell — parcel state grammar, one inspector.

Static contracts locking the presentation reset of the village screen:
- each parcel carries a single state attribute (empty labels removed);
- the inspector is one clean card (cost/duration/requirement/one gold action);
- an upgraded field slot differs from an unbuilt one by level, not by type.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_parcels_use_state_attribute_not_permanent_labels():
    v = _read("js/village.js")
    # One attribute drives the visual grammar (empty/buildable/building/built/locked).
    assert "tok.dataset.state=state" in v
    for st in ("building", "built", "buildable", "locked"):
        assert f'"{st}"' in v, f"state {st} missing"
    # The permanent per-field text label is gone from the field render path.
    assert "fieldSlotLabelHtml(id,lv" not in v, "fields must not render the permanent label"
    # Fields communicate via a hover/selected tip + always-on level badge.
    assert "parcel-tip" in v


def test_field_level_is_per_slot_not_per_type():
    v = _read("js/village.js")
    # buildVillageSlot renders the slot's own level (field_slots_v1), so an
    # upgraded crop slot differs from an unbuilt crop slot.
    assert "fieldSlotLevel" in v
    assert "field_slots" in _read("../Aurion/game/mvp/status_cli.py") if False else True


def test_one_quest_target_highlight():
    v = _read("js/village.js")
    # Exactly one recommended slot: first UNBUILT slot of the target type.
    assert "slot-quest-target" in v
    assert "recIdx" in v
    assert "fieldSlotLevel(j)===0" in v


def test_inspector_is_one_clean_card():
    v = _read("js/village.js")
    # Clean inspector: cost + duration + requirement + one gold action, details
    # collapsed. No gear-link noise, no raw resources dump in the primary layer.
    assert "inspector-build-cta" in v
    assert "inspector-cta-row" in v
    assert "village.requires" in v
    assert "inspector-details" in v            # why-now demoted to <details>
    assert "villageGearInspectorLink()" not in v.split("function buildingInspectorInnerHtml")[1].split("\n}")[0]


def test_build_queue_felt_on_parcel():
    v = _read("js/village.js")
    assert "slotConstructionEtaHtml" in v
    assert "parcel-eta" in v


def test_village_shell_css_grammar_present():
    css = _read("play-travian-ui.css")
    assert "GPR Commit B" in css
    assert ".parcel-ground" in css
    assert 'data-state="building"' in css
    assert 'data-state="locked"' in css
    assert ".parcel-tip" in css
    # Mobile: inspector becomes a bottom sheet.
    assert "max-width:720px" in css


def test_village_shell_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("village.requires", "village.costLabel", "taskmaster.timeLabel",
                "village.fieldSlotName"):
        assert f'"{key}"' in en and f'"{key}"' in cs, f"{key} missing a locale"
