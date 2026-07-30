"""LOCK (Phase 4 HERO, 2026-07-30) — the hero's active spell/item
choice measurably changes the battle outcome in field raids
(not just dungeons).

Owner brief 2026-07-30 (root-first combat rebuild): the hero has
a REAL role in battle that YOU control — active ability per fight,
class shapes style, growth visibly changes combat.

Root diagnosis (pre-Phase-4): battle_v1.py wires hero_spellbook,
gate checks, cooldown persistence, and per-phase spell events —
but the field raid route (/api/game/quick/raid) never forwarded
battle_loadout from the client body into the ATTACK payload. Result:
hero was passive-only in field raids. Dungeons worked because
dungeon_raid.py explicitly builds battle_loadout.

Phase 4 fix (this slice): wire battle_loadout forward in
clients/game_api/quick_actions_route.py for both /quick/raid and
/quick/attack_npc. Then a sim confirms spells fire/skip on gate
and have a measurable effect.

Invariants pinned:
  1. Spell casts when gate is satisfied (hero has required item).
  2. Spell is skipped (not cast) when gate fails (no required item)
     — battle_v1 emits a spell_skipped_no_item event.
  3. SIPHON_FOOD, when cast, drains the defender's food by a
     measurable amount (proves the effect actually applies).
  4. Baseline (no spellbook) causes no spell events at all —
     empty battle_loadout stays silent.
  5. Report shape stable.
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def report() -> dict:
    from tools.phase4_hero_certification_v1 import certify
    return certify()


def test_spell_casts_when_gate_satisfied_v1(report) -> None:
    """staff_resolve + BANNER_RESOLVE_MAJOR spellbook → spell_cast event."""
    b = report["banner_major_cast"]
    assert "BANNER_RESOLVE_MAJOR" in b["spells_cast"], (
        f"PHASE 4 SPELL FAIL: BANNER_RESOLVE_MAJOR did not cast when "
        f"hero had staff_resolve. spells_cast={b['spells_cast']}, "
        f"spells_skipped={b['spells_skipped']}. Gate checking is broken or "
        f"the payload wire is dropping hero_spellbook."
    )


def test_spell_skips_when_gate_fails_v1(report) -> None:
    """No item in inventory → spell_skipped_no_item event, no cast."""
    d = report["banner_no_item_skipped"]
    assert "BANNER_RESOLVE_MAJOR" not in d["spells_cast"], (
        f"PHASE 4 GATE FAIL: BANNER_RESOLVE_MAJOR CAST despite empty hero "
        f"inventory. spells_cast={d['spells_cast']}. Client-selected spell "
        f"ids should NOT be trusted; battle_v1 must fail gate on missing item."
    )
    assert "BANNER_RESOLVE_MAJOR" in d["spells_skipped"], (
        f"PHASE 4 GATE FAIL: expected BANNER_RESOLVE_MAJOR to be skipped "
        f"without staff_resolve. spells_skipped={d['spells_skipped']}."
    )


def test_siphon_measurably_drains_defender_v1(report) -> None:
    """SIPHON_FOOD with scroll_siphon must drain a measurable amount of
    food from the defender village. This is the direct proof that
    battle_loadout is being read AND the spell effect is being applied."""
    c = report["siphon_food_cast"]
    assert "SIPHON_FOOD" in c["spells_cast"], (
        f"PHASE 4 SPELL FAIL: SIPHON_FOOD did not cast with scroll_siphon."
    )
    drained = int(c["food_drained"])
    assert drained >= 25, (
        f"PHASE 4 EFFECT FAIL: SIPHON_FOOD cast but only drained {drained} "
        f"food (config amount is 40, less capped by defender balance). "
        f"Effect isn't reaching state."
    )


def test_baseline_no_spellbook_is_silent_v1(report) -> None:
    """Empty spellbook → no spell events. Guards against a bug that would
    fire a default spell without the player picking one."""
    a = report["baseline_no_spell"]
    assert a["spells_cast"] == [], (
        f"PHASE 4 BASELINE FAIL: no spellbook but spells_cast="
        f"{a['spells_cast']}. Something is auto-selecting a spell."
    )
    assert a["spells_skipped"] == [], (
        f"PHASE 4 BASELINE FAIL: no spellbook but spells_skipped="
        f"{a['spells_skipped']}."
    )


def test_quick_raid_route_forwards_battle_loadout_v1() -> None:
    """Regression guard on the wire — the /quick/raid handler MUST
    forward battle_loadout (or a spell_id shortcut) from body to
    payload. Read the source to prove the plumbing is present."""
    from pathlib import Path
    route_path = Path(__file__).resolve().parents[1] / "clients" / "game_api" / "quick_actions_route.py"
    src = route_path.read_text(encoding="utf-8")
    assert 'body.get("battle_loadout")' in src, (
        "PHASE 4 WIRE FAIL: /quick/raid route no longer reads "
        "body.get('battle_loadout'). Hero spells drop back to dungeon-only."
    )
    assert '"battle_loadout"' in src and "hero_spellbook" in src, (
        "PHASE 4 WIRE FAIL: route no longer builds a battle_loadout with "
        "hero_spellbook in the ATTACK payload."
    )


def test_report_shape_stable_v1(report) -> None:
    assert report.get("schema") == "phase4_hero_certification_v1"
    assert isinstance(report.get("rows"), list) and len(report["rows"]) >= 4
    for named in ("baseline_no_spell", "banner_major_cast",
                  "siphon_food_cast", "banner_no_item_skipped"):
        assert named in report and isinstance(report[named], dict)
        row = report[named]
        for k in ("label", "spellbook", "winner", "atk_loss_pct",
                  "food_drained", "spells_cast", "spells_skipped"):
            assert k in row, f"Phase 4 row {named} missing key {k!r}"
