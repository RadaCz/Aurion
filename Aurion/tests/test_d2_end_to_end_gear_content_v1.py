"""D2 end-to-end content verification (2026-07-13 Round 4 audit).

FINAL_REPORT_2 flagged "add one real gear item with damage_boost affix" as
owner-only. Re-audit against content: `gear_v1.json.gear_templates`
already ships THREE items with `affix: "damage_boost"`:
  - armor_uncommon "Reinforced Vest"
  - armor_epic "Dragon Scale"
  - sword_uncommon "Tempered Blade"
Plus the affix contract in the same file (`affixes.damage_boost.value: 8`).

So the D2 loop is content-complete out of the box. Any dungeon drop that
rolls an uncommon armor and equips it lights up the Round-2 bridge,
`player_damage_multiplier` bumps 1000 → 1080, resolve_battle_v1 uses the
composed multiplier at line 647.

These tests codify that end-to-end truth (against the shipped content),
so a future edit to the gear catalog cannot silently break D2 for a
player who does own a canonical damage_boost item.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _gear() -> dict:
    return json.loads((ROOT / "game" / "content" / "gear_v1.json").read_text(encoding="utf-8"))


def test_damage_boost_affix_present_in_contract_v1() -> None:
    """The affix contract must define damage_boost with a positive value —
    otherwise the D2 bridge's item_damage_bonus_pct returns 0 for every item."""
    aff = _gear().get("affixes") or {}
    d = aff.get("damage_boost")
    assert isinstance(d, dict), "damage_boost affix contract missing"
    val = int(d.get("value") or 0)
    assert val > 0, f"damage_boost.value={val} — must be positive for the wire to matter"


def test_shipped_damage_boost_items_exist_v1() -> None:
    """At least one shipped template must carry damage_boost so the D2 loop
    can light up on a real player without content patching."""
    temps = _gear().get("gear_templates") or []
    dboost = [t for t in temps if isinstance(t, dict) and t.get("affix") == "damage_boost"]
    assert dboost, "no shipped gear_templates carry affix=damage_boost — D2 wire is dead content-wise"
    # Spot-check coverage across slots so the player has multiple ways to get one.
    slots = {str(t.get("slot") or "") for t in dboost}
    assert len(slots) >= 2, f"damage_boost only in {slots} — spread it across slots for real D2 coverage"


def test_shipped_damage_boost_items_have_valid_rarity_v1() -> None:
    """Each shipped damage_boost item must have a rarity that appears in the
    drop tables' rarity_weights — otherwise the drop pipeline can never
    surface it to a player."""
    temps = _gear().get("gear_templates") or []
    dboost = [t for t in temps if isinstance(t, dict) and t.get("affix") == "damage_boost"]
    rarities = _gear().get("rarities") or {}
    for t in dboost:
        r = str(t.get("rarity") or "")
        assert r in rarities, f"damage_boost item {t.get('id')} has unknown rarity {r!r}"


def test_bridge_lights_up_for_shipped_reinforced_vest_v1(tmp_path: Path) -> None:
    """Seed a player with the shipped 'Reinforced Vest' (armor_uncommon,
    damage_boost) equipped and prove the bridge composes a non-identity
    multiplier. Guards the whole D2 chain end to end against a content-only
    edit that removes damage_boost from the shipped templates."""
    from game.gear.hero_gear_battle_bridge_v1 import apply_hero_gear_to_modifiers

    inv = {
        "schema": "inventory_v0",
        "items": [
            {
                # item_id, slot, name, rarity, affix mirror armor_uncommon in gear_v1.json
                "item_id": "player_vest_1",
                "type": "equipment",
                "owner_id": "p1",
                "slot": "body",
                "key": "armor_uncommon",
                "rarity": "uncommon",
                "affix": "damage_boost",
                "source": {"kind": "dungeon_clear"},
            }
        ],
        "equipped_by_player": {"p1": {"body": "player_vest_1"}},
    }
    (tmp_path / "inventory.json").write_text(json.dumps(inv), encoding="utf-8")
    modifiers: dict = {}
    apply_hero_gear_to_modifiers(
        workdir=str(tmp_path), attacker_id="p1", modifiers=modifiers, repo_root=ROOT
    )
    # damage_boost.value = 8 (integer percent) → mult_milli = 1080
    assert modifiers["player_damage_multiplier"] > 1000, modifiers
    assert modifiers["player_damage_multiplier"] == 1080, (
        f"expected 1080 (8% from shipped affix contract), got {modifiers['player_damage_multiplier']}"
    )
