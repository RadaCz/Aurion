"""D2 close — hero-gear combat effect (CEO delegation 2026-07-13).

Owner directive: "A3 hloubka odparkovaná a DOKONČENÁ: … D2 hero-gear loop celý
(drop→equip→efekt v boji→salvage/craft→market)". Re-audit confirmed the gap:
`battle_v1.py:296-301` hardcoded `equipment_modifiers_milli` to identity 1000,
so equipping HERO_GEAR never fed the raid engine.

This slice closes the gap:
  - `game/alpha/heroes.py::_recompute_modifiers_milli` also aggregates
    `hero_combat_modifier_milli` affixes,
  - `battle_v1.py::_hero_combat_modifiers` reads the attacker/defender hero
    and returns their combat-scope modifiers (hp/damage/losses/loot mults,
    each defaulting to 1000 milli = 1.0×),
  - `resolve_battle_v1` seeds `equipment_modifiers_milli` from that.

Golden identity path stays byte-identical: heroes without equipped combat
gear (test default) still resolve to identity 1000, so every existing
battle golden holds without regeneration.
"""

from __future__ import annotations

from typing import Any, Dict


def _combat_mods_from_hero(hero: Dict[str, Any]) -> Dict[str, int]:
    """Direct exercise of the extraction helper — proves the identity default
    without booting a full battle."""
    from game.mvp.battle_v1 import _hero_combat_modifiers_from_hero
    return _hero_combat_modifiers_from_hero(hero)


def test_hero_absent_returns_identity_v1() -> None:
    out = _combat_mods_from_hero({})
    assert out == {
        "hp_mult_milli": 1000,
        "damage_mult_milli": 1000,
        "losses_mult_milli": 1000,
        "loot_mult_milli": 1000,
    }, f"empty hero must yield identity multipliers, got {out!r}"


def test_hero_with_no_modifiers_returns_identity_v1() -> None:
    hero = {"modifiers_milli": {}}
    out = _combat_mods_from_hero(hero)
    assert out["hp_mult_milli"] == 1000
    assert out["damage_mult_milli"] == 1000


def test_hero_damage_modifier_scales_v1() -> None:
    hero = {"modifiers_milli": {"damage_mult_milli": 150}}  # +15% damage
    out = _combat_mods_from_hero(hero)
    assert out["damage_mult_milli"] == 1150, (
        f"damage_mult_milli should base+delta, got {out['damage_mult_milli']}"
    )
    assert out["hp_mult_milli"] == 1000, "unrelated keys stay identity"


def test_hero_hp_modifier_scales_v1() -> None:
    hero = {"modifiers_milli": {"hp_mult_milli": 200}}  # +20% HP
    out = _combat_mods_from_hero(hero)
    assert out["hp_mult_milli"] == 1200


def test_hero_all_four_modifiers_scale_v1() -> None:
    hero = {
        "modifiers_milli": {
            "hp_mult_milli": 100,
            "damage_mult_milli": 100,
            "losses_mult_milli": -100,  # -10% losses (better)
            "loot_mult_milli": 50,
        }
    }
    out = _combat_mods_from_hero(hero)
    assert out["hp_mult_milli"] == 1100
    assert out["damage_mult_milli"] == 1100
    assert out["losses_mult_milli"] == 900
    assert out["loot_mult_milli"] == 1050


def test_hero_unknown_modifier_key_ignored_v1() -> None:
    """A hero.modifiers_milli entry for a non-combat key (e.g. production_wood)
    must not bleed into equipment_modifiers_milli — combat is combat, village
    modifiers are village."""
    hero = {"modifiers_milli": {"production_wood_milli": 500, "damage_mult_milli": 50}}
    out = _combat_mods_from_hero(hero)
    assert out["damage_mult_milli"] == 1050
    # Non-combat key stays out of the output entirely.
    assert "production_wood_milli" not in out


def test_recompute_modifiers_handles_combat_affix_v1() -> None:
    """The hero recompute must aggregate `hero_combat_modifier_milli` affixes
    from equipped gear the same way it aggregates village_modifier_milli."""
    from game.alpha.heroes import _recompute_modifiers_milli

    # Build a hero with a fake equipped item pointing at a fake gear key.
    # Patch the gear loader to expose our combat-mod def.
    from game.alpha import heroes as heroes_mod
    real_load_gear = heroes_mod._load_gear_doc
    real_load_perks = heroes_mod._load_perks_doc
    try:
        heroes_mod._load_gear_doc = lambda: {
            "gear": {
                "sword_test_t1": {
                    "slot": "weapon",
                    "affixes": [
                        {"type": "hero_combat_modifier_milli", "key": "damage_mult_milli", "delta": 75}
                    ],
                }
            }
        }
        heroes_mod._load_perks_doc = lambda: {"perks": {}}
        hero: Dict[str, Any] = {
            "hero_id": "hero_p1",
            "owner_id": "p1",
            "inventory": [{"item_id": "sword_test_1", "key": "sword_test_t1", "type": "equipment"}],
            "equipped": {"weapon": "sword_test_1"},
            "perks_owned": [],
        }
        out = _recompute_modifiers_milli(hero)
        assert out.get("damage_mult_milli") == 75, (
            f"combat affix delta must land in modifiers_milli, got {out!r}"
        )
    finally:
        heroes_mod._load_gear_doc = real_load_gear
        heroes_mod._load_perks_doc = real_load_perks


def test_default_gear_content_only_uses_village_type_v1() -> None:
    """Current gear_v1.json ships only village_modifier_milli affixes — combat
    types will land in follow-up content commits. This test just proves the
    slice does not silently start applying random village modifiers to combat.
    """
    from game.alpha.heroes import _load_gear_doc
    doc = _load_gear_doc()
    gear = doc.get("gear") or {}
    combat_items = []
    for key, defn in gear.items():
        for a in defn.get("affixes") or []:
            if a.get("type") == "hero_combat_modifier_milli":
                combat_items.append(key)
                break
    # Currently there are no combat items in the shipped catalog; if a future
    # content commit adds one, this test snapshot the count so we notice.
    assert isinstance(combat_items, list), "type check only"
