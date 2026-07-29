"""LOCK (Phase D3, 2026-07-29): perks on damage/tank paths now feed
`hero.modifiers_milli` via the recompute union, same authority gear
uses.

Pre-D3:
  * _recompute_modifiers_milli's perk loop accepted only
    `village_modifier_milli` — so a warrior's damage/tank perks fed
    village economy but nothing about combat. The perk-panel showed
    +50% food or +5% village defense; battle_v1 never saw the hero-
    scope combat mults.

D3 (owner 2026-07-29): extended the accept-set to include
`hero_combat_modifier_milli`. Damage path perks (RAIDER_I, VANGUARD_I)
now author damage_mult_milli. Tank path perks (WARRIOR_GRIT_I/II,
IRONWALL_I, PROVISION_I) author hp_mult_milli or losses_mult_milli.
Utility path stays village-scope by design.

Pins:
  1. Content: every shipped damage-path perk carries a
     `hero_combat_modifier_milli.damage_mult_milli` effect entry.
  2. Content: every shipped tank-path perk carries a
     `hero_combat_modifier_milli.{hp_mult_milli,losses_mult_milli}` entry.
  3. Utility path stays village-scope (owner brief).
  4. Recompute end-to-end: a hero with a damage perk owned lands the
     damage_mult_milli delta in modifiers_milli; battle_v1 reads it via
     _hero_combat_modifiers.
  5. Existing village effects on damage/tank perks are preserved (D3
     is additive, not replacing) — the "thematic flavor" village
     production stays.
  6. i18n: 4 new perks.effect.hero_* keys in en.js AND cs.js so the
     panel doesn't leak raw milli labels into the CS locale.
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PERKS_PATH = ROOT / "game" / "content" / "heroes" / "perks_v1.json"

_HERO_COMBAT_KEYS = {"damage_mult_milli", "hp_mult_milli", "losses_mult_milli", "loot_mult_milli"}


def _perks() -> dict:
    return json.loads(PERKS_PATH.read_text(encoding="utf-8"))["perks"]


def _combat_keys(pdef: dict) -> set[str]:
    effs = pdef.get("effects") if isinstance(pdef.get("effects"), list) else []
    out: set[str] = set()
    for e in effs:
        if not isinstance(e, dict):
            continue
        if str(e.get("type") or "") != "hero_combat_modifier_milli":
            continue
        k = str(e.get("key") or "").strip()
        if k in _HERO_COMBAT_KEYS:
            out.add(k)
    return out


def _village_keys(pdef: dict) -> set[str]:
    effs = pdef.get("effects") if isinstance(pdef.get("effects"), list) else []
    out: set[str] = set()
    for e in effs:
        if not isinstance(e, dict):
            continue
        if str(e.get("type") or "") == "village_modifier_milli":
            k = str(e.get("key") or "").strip()
            if k:
                out.add(k)
    return out


def test_damage_path_perks_carry_damage_mult_milli_v1() -> None:
    """Damage path perks must express damage on the hero — otherwise the
    path is only cosmetic. Village production may accompany but is not
    sufficient (that was the pre-D3 gap)."""
    missing = []
    for pid, pdef in _perks().items():
        if pdef.get("path") != "damage":
            continue
        if "damage_mult_milli" not in _combat_keys(pdef):
            missing.append(pid)
    assert not missing, (
        f"D3 REGRESSION: damage-path perks missing damage_mult_milli — "
        f"{missing}. Every damage-path perk must feed the hero-combat "
        f"authority per owner brief 2026-07-29."
    )


def test_tank_path_perks_carry_hp_or_losses_mult_milli_v1() -> None:
    """Tank path perks must express hero HP or loss reduction. Owner:
    'tank path → hp_mult_milli/losses_mult_milli (hrdina, ne vesnice)'."""
    missing = []
    for pid, pdef in _perks().items():
        if pdef.get("path") != "tank":
            continue
        ck = _combat_keys(pdef)
        if not (ck & {"hp_mult_milli", "losses_mult_milli"}):
            missing.append((pid, sorted(ck)))
    assert not missing, (
        f"D3 REGRESSION: tank-path perks missing hp_mult_milli / "
        f"losses_mult_milli — {missing}. Village defense on its own is "
        f"the pre-D3 gap (feeds village, not battle)."
    )


def test_utility_path_perks_stay_village_or_specialised_v1() -> None:
    """Utility perks intentionally do NOT feed hero-combat modifiers per
    owner brief ('utility zůstává ekonomika'). If a future edit slips a
    combat mult onto a utility perk, either the path is being pivoted
    (owner call, escalate) or the perk is misclassified."""
    offenders = []
    for pid, pdef in _perks().items():
        if pdef.get("path") != "utility":
            continue
        if _combat_keys(pdef):
            offenders.append(pid)
    assert not offenders, (
        f"D3 SCOPE FAIL: utility-path perks carry hero_combat_modifier_milli "
        f"— {offenders}. Utility is economic per owner brief."
    )


def test_village_effects_preserved_on_damage_and_tank_v1() -> None:
    """D3 is ADDITIVE. Damage/tank perks kept their pre-D3 village
    production/defense effects (thematic flavor) — a future edit that
    silently strips them changes the path from 'both' to 'combat-only'
    and shifts the perk-tree's flavor."""
    missing = []
    for pid, pdef in _perks().items():
        if pdef.get("path") not in ("damage", "tank"):
            continue
        if not _village_keys(pdef):
            missing.append(pid)
    assert not missing, (
        f"D3 REGRESSION: damage/tank perks lost their village-scope effect — "
        f"{missing}. D3 was authorized as additive; if you want to drop the "
        f"village half, escalate to owner (path pivot, not a slip)."
    )


def test_recompute_lands_damage_perk_into_modifiers_milli_v1(tmp_path) -> None:
    """End-to-end pin: a hero owning PERK_VANGUARD_I gets the perk's
    damage_mult_milli delta in `hero.modifiers_milli`, which battle_v1
    then reads via _hero_combat_modifiers."""
    from game.alpha.heroes import _recompute_modifiers_milli
    hero = {
        "hero_id": "hero_p1",
        "owner_id": "p1",
        "class": "warrior",
        "level": 3,
        "xp": 200,
        "perks_owned": ["PERK_VANGUARD_I"],
        "inventory": [],
        "equipped": {},
        "modifiers_milli": {},
    }
    mods = _recompute_modifiers_milli(hero)
    assert mods.get("damage_mult_milli", 0) > 0, (
        f"D3 REGRESSION: PERK_VANGUARD_I did not land damage_mult_milli. "
        f"modifiers_milli={mods}. Either the perk lost its effect or the "
        f"accept-set extension in _recompute_modifiers_milli regressed."
    )
    # Village production still lands (additive).
    assert mods.get("production_iron_milli", 0) > 0, mods


def test_recompute_lands_tank_perk_into_hp_or_loss_v1(tmp_path) -> None:
    """End-to-end pin: PERK_WARRIOR_GRIT_II (L4 warrior) lands
    hp_mult_milli into modifiers_milli."""
    from game.alpha.heroes import _recompute_modifiers_milli
    hero = {
        "hero_id": "hero_p1",
        "owner_id": "p1",
        "class": "warrior",
        "level": 4,
        "xp": 300,
        "perks_owned": ["PERK_WARRIOR_GRIT_II"],
        "inventory": [],
        "equipped": {},
        "modifiers_milli": {},
    }
    mods = _recompute_modifiers_milli(hero)
    assert mods.get("hp_mult_milli", 0) > 0, mods
    # Village defense stays (additive).
    assert mods.get("defense_milli", 0) > 0, mods


def test_ironwall_perk_reduces_losses_via_negative_delta_v1(tmp_path) -> None:
    """PERK_WARRIOR_IRONWALL_I authors losses_mult_milli with a NEGATIVE
    delta — the semantic for loss reduction (multiplier < 1000 = fewer
    losses). A future edit that flips the sign silently doubles losses."""
    from game.alpha.heroes import _recompute_modifiers_milli
    hero = {
        "hero_id": "hero_p1",
        "owner_id": "p1",
        "class": "warrior",
        "level": 3,
        "xp": 200,
        "perks_owned": ["PERK_WARRIOR_IRONWALL_I"],
        "inventory": [],
        "equipped": {},
        "modifiers_milli": {},
    }
    mods = _recompute_modifiers_milli(hero)
    v = mods.get("losses_mult_milli")
    assert v is not None, mods
    assert v < 0, (
        f"D3 SIGN FAIL: IRONWALL should REDUCE losses (negative delta), "
        f"got {v}. Positive delta would INCREASE losses."
    )


def test_hero_combat_effect_i18n_keys_present_in_both_locales_v1() -> None:
    """The 4 new perks.effect.hero_* keys must ship in en.js AND cs.js
    so the CS locale doesn't leak the raw modifier name."""
    needed = [
        "perks.effect.hero_damage_mult_milli",
        "perks.effect.hero_hp_mult_milli",
        "perks.effect.hero_losses_mult_milli",
        "perks.effect.hero_loot_mult_milli",
    ]
    for locale in ("en", "cs"):
        text = (ROOT / "aurion_web" / "i18n" / f"{locale}.js").read_text(encoding="utf-8")
        for k in needed:
            assert f'"{k}"' in text, f"{locale}.js missing {k}"
