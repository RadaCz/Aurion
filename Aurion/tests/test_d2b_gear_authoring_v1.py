"""LOCK (Phase D2B, 2026-07-29) — 27 shipped gear templates carry
combat_affixes matching the owner's slot + set + rarity rules.

D2A wired the recompute path but authored placeholder combat_affixes on
only two pieces (armor_epic, sword_uncommon) so the boundary verify had
non-zero delta to prove. D2B fills in the remaining 25, scaled by
rarity so a mythic drop is dramatically stronger than an uncommon.

Owner brief 2026-07-29:
  * weapon → damage;
  * body   → hp + loss (dual axis, defensive slot);
  * head   → mix hp/damage (alternating by rarity);
  * sets:    vanguard=damage, warden=hp+loss, sovereign=loot;
  * rarity MONOTONE on the primary axis — "not flat like the old +8%";
  * placeholders — D5 auto-tune finalises magnitudes.

These pins codify STRUCTURE, not FINAL BALANCE. Magnitude cells stay
tolerant so D5 can retune inside a band without tripping the guard, but
any content edit that breaks slot-theme or the monotone order surfaces
here at commit time.
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GEAR_PATH = ROOT / "game" / "content" / "gear_v1.json"

# Rarity ordering (weakest → strongest) used by every monotone check.
RARITY_ORDER = ("uncommon", "rare", "epic", "legendary", "mythic")

# Combat keys the guard cares about. Sign tracks the "beneficial" direction:
#   damage/hp/loot → positive delta helps;
#   losses         → negative delta helps (fewer losses).
_HELPFUL_SIGN = {
    "damage_mult_milli": +1,
    "hp_mult_milli":     +1,
    "loot_mult_milli":   +1,
    "losses_mult_milli": -1,
}


def _templates() -> list[dict]:
    return json.loads(GEAR_PATH.read_text(encoding="utf-8"))["gear_templates"]


def _by_id(templates: list[dict]) -> dict[str, dict]:
    return {str(t.get("id") or ""): t for t in templates if isinstance(t, dict)}


def _combat_affixes(tpl: dict) -> list[dict]:
    ca = tpl.get("combat_affixes")
    return list(ca) if isinstance(ca, list) else []


def _keys_present(tpl: dict) -> set[str]:
    return {str(e.get("key") or "").strip() for e in _combat_affixes(tpl)}


def _delta(tpl: dict, key: str) -> int | None:
    for e in _combat_affixes(tpl):
        if not isinstance(e, dict):
            continue
        if str(e.get("key") or "") == key:
            try:
                return int(e.get("delta") or 0)
            except (ValueError, TypeError):
                return None
    return None


def _helpfulness(tpl: dict, key: str) -> int | None:
    d = _delta(tpl, key)
    if d is None:
        return None
    sign = _HELPFUL_SIGN.get(key)
    if sign is None:
        return None
    return sign * d  # positive = benefits the player, magnitude = strength.


# --------------------------------------------------------------------- #
# Structure: every non-common template has combat_affixes.               #
# --------------------------------------------------------------------- #

def test_every_non_common_template_has_combat_affixes_v1() -> None:
    """Commons stay bare (starter pieces). Everything else must carry
    combat_affixes — otherwise it's dead loot the recompute ignores."""
    missing = []
    for t in _templates():
        rarity = str(t.get("rarity") or "")
        if rarity == "common":
            continue
        ca = _combat_affixes(t)
        if not ca:
            missing.append(t.get("id"))
    assert not missing, (
        f"D2B REGRESSION: {len(missing)} non-common templates lack "
        f"combat_affixes — {missing}. Every dropped non-common must feed a "
        f"combat modifier or the reward→power loop is dead for that piece."
    )


def test_common_pieces_stay_bare_v1() -> None:
    """Commons are intentional starter pieces — no combat_affixes."""
    offenders = []
    for t in _templates():
        if str(t.get("rarity") or "") != "common":
            continue
        if _combat_affixes(t):
            offenders.append(t.get("id"))
    assert not offenders, (
        f"D2B INVARIANT VIOLATED: common pieces gained combat_affixes — "
        f"{offenders}. Commons stay bare so uncommon+ has a real rung."
    )


# --------------------------------------------------------------------- #
# Slot theme: owner's D2B mapping.                                       #
# --------------------------------------------------------------------- #

def test_non_set_weapon_pieces_carry_damage_v1() -> None:
    """weapon → damage (owner brief). Non-set sword_* pieces must include
    damage_mult_milli in combat_affixes."""
    offenders = []
    for t in _templates():
        if t.get("set") or t.get("slot") != "weapon" or t.get("rarity") == "common":
            continue
        if "damage_mult_milli" not in _keys_present(t):
            offenders.append(t.get("id"))
    assert not offenders, (
        f"D2B THEME FAIL: non-set weapons must carry damage_mult_milli — "
        f"missing on {offenders}."
    )


def test_non_set_body_pieces_carry_hp_and_loss_v1() -> None:
    """body → hp + loss (owner brief). Both axes present."""
    offenders = []
    for t in _templates():
        if t.get("set") or t.get("slot") != "body" or t.get("rarity") == "common":
            continue
        keys = _keys_present(t)
        if "hp_mult_milli" not in keys or "losses_mult_milli" not in keys:
            offenders.append((t.get("id"), sorted(keys)))
    assert not offenders, (
        f"D2B THEME FAIL: non-set body pieces must carry hp_mult_milli AND "
        f"losses_mult_milli — {offenders}."
    )


def test_non_set_head_pieces_are_hp_or_damage_v1() -> None:
    """head → mix hp/damage (owner brief). Each head piece has one of the
    two, not something off-theme (loot on a helmet is a lie)."""
    ALLOWED = {"hp_mult_milli", "damage_mult_milli"}
    offenders = []
    for t in _templates():
        if t.get("set") or t.get("slot") != "head" or t.get("rarity") == "common":
            continue
        keys = _keys_present(t)
        if not keys.issubset(ALLOWED):
            offenders.append((t.get("id"), sorted(keys)))
        if not keys:
            offenders.append((t.get("id"), []))
    assert not offenders, (
        f"D2B THEME FAIL: non-set heads must carry hp or damage only — "
        f"{offenders}."
    )


# --------------------------------------------------------------------- #
# Set themes.                                                            #
# --------------------------------------------------------------------- #

def test_vanguard_set_is_damage_v1() -> None:
    offenders = []
    for t in _templates():
        if t.get("set") != "vanguard":
            continue
        if "damage_mult_milli" not in _keys_present(t):
            offenders.append(t.get("id"))
    assert not offenders, (
        f"D2B SET FAIL: vanguard pieces must carry damage_mult_milli — {offenders}"
    )


def test_warden_set_is_hp_and_loss_v1() -> None:
    offenders = []
    for t in _templates():
        if t.get("set") != "warden":
            continue
        keys = _keys_present(t)
        if "hp_mult_milli" not in keys or "losses_mult_milli" not in keys:
            offenders.append((t.get("id"), sorted(keys)))
    assert not offenders, (
        f"D2B SET FAIL: warden pieces must carry hp+losses — {offenders}"
    )


def test_sovereign_set_is_loot_v1() -> None:
    offenders = []
    for t in _templates():
        if t.get("set") != "sovereign":
            continue
        if "loot_mult_milli" not in _keys_present(t):
            offenders.append(t.get("id"))
    assert not offenders, (
        f"D2B SET FAIL: sovereign pieces must carry loot_mult_milli — {offenders}"
    )


# --------------------------------------------------------------------- #
# Rarity monotonicity.                                                   #
# --------------------------------------------------------------------- #

def test_rarity_monotone_per_slot_and_key_v1() -> None:
    """Within a slot (and set-family), a strictly higher rarity must be
    strictly stronger on any combat key both pieces carry.

    Concrete: sword_uncommon.damage < sword_rare.damage < sword_epic.damage < ...
    Same for body pieces' hp/loss and set pieces on their theme axis.
    A tie is not allowed on the primary axis — "not flat like the old +8%".
    """
    offenders = []
    templates = _templates()

    # Group by (slot, set) so vanguard uncommon vs non-set uncommon aren't
    # compared (they belong to different rungs of the ladder).
    groups: dict[tuple[str, str], dict[str, dict]] = {}
    for t in templates:
        if str(t.get("rarity") or "") == "common":
            continue
        gkey = (str(t.get("slot") or ""), str(t.get("set") or ""))
        groups.setdefault(gkey, {})[str(t.get("rarity") or "")] = t

    for gkey, by_rarity in groups.items():
        # Which combat keys are shared across this group? Enforce monotone
        # only on those (a template with a unique key has no comparison).
        rarities_present = [r for r in RARITY_ORDER if r in by_rarity]
        if len(rarities_present) < 2:
            continue
        # Intersection of keys across all rarities in this group.
        shared_keys: set[str] | None = None
        for r in rarities_present:
            keys_r = _keys_present(by_rarity[r])
            shared_keys = keys_r if shared_keys is None else (shared_keys & keys_r)
        shared_keys = shared_keys or set()
        for key in sorted(shared_keys):
            hs = []
            for r in rarities_present:
                h = _helpfulness(by_rarity[r], key)
                if h is None:
                    hs = []
                    break
                hs.append((r, h))
            if not hs:
                continue
            for i in range(len(hs) - 1):
                (r_lo, h_lo), (r_hi, h_hi) = hs[i], hs[i + 1]
                if not (h_lo < h_hi):
                    offenders.append(
                        f"{gkey[0]}[set={gkey[1] or 'none'}].{key}: "
                        f"{r_lo}({h_lo}) is not strictly weaker than {r_hi}({h_hi})"
                    )
    assert not offenders, (
        "D2B RARITY MONOTONE FAIL: higher rarity must be strictly stronger.\n"
        + "\n".join(offenders)
    )


# --------------------------------------------------------------------- #
# Q2 consistency (label doesn't lie).                                    #
# --------------------------------------------------------------------- #

def test_affix_label_matches_combat_key_v1() -> None:
    """If a template's paperdoll `affix` label is set AND combat_affixes are
    authored, the label's semantic key must appear in combat_affixes. A
    "+Damage" label with only hp+loss underneath is a lie to the player.

    D2A shipped this guard in the union test file; D2B keeps it here too
    so a content-only edit that regresses the label alignment fires under
    D2B's dedicated file, not only via the wire tests.
    """
    LABEL_TO_KEY = {
        "damage_boost":   "damage_mult_milli",
        "hp_boost":       "hp_mult_milli",
        "loot_boost":     "loot_mult_milli",
        "loss_reduction": "losses_mult_milli",
    }
    offenders = []
    for t in _templates():
        label = t.get("affix")
        if not label:
            continue
        ca = _combat_affixes(t)
        if not ca:
            continue
        expected = LABEL_TO_KEY.get(str(label))
        if not expected:
            offenders.append((t.get("id"), label, "unknown affix label"))
            continue
        if expected not in _keys_present(t):
            offenders.append((t.get("id"), label, f"missing {expected}"))
    assert not offenders, (
        f"D2B LABEL LIES: {offenders}"
    )


# --------------------------------------------------------------------- #
# End-to-end: recompute reads the D2B authoring correctly.               #
# --------------------------------------------------------------------- #

def _write_hero_with_equipped(tmp_path: Path, gear_id: str, slot: str) -> None:
    heroes = {
        "schema": "heroes_v1",
        "items": [{
            "hero_id": "hero_p1",
            "owner_id": "p1",
            "class": "warrior",
            "level": 1,
            "xp": 0,
            "perks_owned": [],
            "inventory": [],
            "equipped": {},
            "modifiers_milli": {},
        }],
    }
    (tmp_path / "heroes.json").write_text(
        json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )
    inv = {
        "schema": "inventory_v1",
        "items": [{
            "item_id": "it1",
            "type": "equipment",
            "key": gear_id,
            "slot": slot,
            "owner_id": "p1",
            "qty": 1,
        }],
        "equipped_by_player": {"p1": {slot: "it1"}},
    }
    (tmp_path / "inventory.json").write_text(
        json.dumps(inv, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )


def test_recompute_produces_d2b_deltas_for_mythic_head_v1(tmp_path) -> None:
    """Equip helmet_mythic (hp_boost, delta +500) and confirm the recompute
    lands hp_mult_milli=500 — proves the D2B authoring reaches the union
    pipe end-to-end."""
    from game.alpha.heroes import _load, _recompute_modifiers_milli
    _write_hero_with_equipped(tmp_path, "helmet_mythic", "head")
    data = _load(str(tmp_path))
    hero = data["items"][0]
    mods = _recompute_modifiers_milli(hero, workdir=str(tmp_path))
    assert mods.get("hp_mult_milli") == 500, mods


def test_recompute_produces_d2b_dual_axis_for_epic_body_v1(tmp_path) -> None:
    """armor_epic authored as hp +96, loss -96. Recompute must land BOTH
    keys — dual-axis piece is the compound-benefit shape D2B introduces."""
    from game.alpha.heroes import _load, _recompute_modifiers_milli
    _write_hero_with_equipped(tmp_path, "armor_epic", "body")
    data = _load(str(tmp_path))
    hero = data["items"][0]
    mods = _recompute_modifiers_milli(hero, workdir=str(tmp_path))
    assert mods.get("hp_mult_milli") == 96, mods
    assert mods.get("losses_mult_milli") == -96, mods


def test_recompute_produces_d2b_loot_for_sovereign_legendary_v1(tmp_path) -> None:
    """Sovereign set → loot theme. Equip a sovereign piece and prove the
    loot_mult_milli lands."""
    from game.alpha.heroes import _load, _recompute_modifiers_milli
    _write_hero_with_equipped(tmp_path, "armor_sovereign_legendary", "body")
    data = _load(str(tmp_path))
    hero = data["items"][0]
    mods = _recompute_modifiers_milli(hero, workdir=str(tmp_path))
    assert mods.get("loot_mult_milli") == 280, mods
