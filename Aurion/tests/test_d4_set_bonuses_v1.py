"""LOCK (Phase D4, 2026-07-29) — 2/3-piece set bonuses fire deterministically
on top of individual gear combat_affixes.

Owner brief 2026-07-29 (D4):
  * 3 shipped sets — vanguard (damage), warden (survivability), sovereign
    (loot) — carry a 2-piece bonus and a 3-piece bonus.
  * Bonuses STACK additively: a 3-piece wearer gets both tiers (2p + 3p
    deltas summed). Total > 2p subset > 1-piece → the set becomes a
    legible power spike.
  * Recompute is regenerative (rebuilds `out` from scratch each call),
    so the mint side is exactly-once — calling recompute twice on the
    same equipment state produces the same modifiers_milli.
  * Set themes track individual-piece themes (owner's D2B mapping):
    vanguard bonuses = damage_mult_milli;
    warden bonuses = hp_mult_milli + losses_mult_milli;
    sovereign bonuses = loot_mult_milli.
  * Magnitudes are placeholders — D5 auto-tune finalises.

These pins codify STRUCTURE + EXACTLY-ONCE + THEMATIC ALIGNMENT.
Magnitude cells stay tolerant so D5 can retune inside a band.
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GEAR_PATH = ROOT / "game" / "content" / "gear_v1.json"


def _write_hero(tmp_path: Path, *, owner_id: str = "p1") -> None:
    (tmp_path / "heroes.json").write_text(
        json.dumps({
            "schema": "heroes_v1",
            "items": [{
                "hero_id": "hero_" + owner_id,
                "owner_id": owner_id,
                "class": "warrior",
                "level": 5,
                "xp": 400,
                "perks_owned": [],
                "inventory": [],
                "equipped": {},
                "modifiers_milli": {},
            }],
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )


def _write_inventory_with_pieces(tmp_path: Path, *, owner_id: str,
                                 pieces: list[tuple[str, str]]) -> None:
    """pieces: list of (gear_id, slot) tuples for equipped items."""
    items = []
    equipped = {}
    for idx, (gear_id, slot) in enumerate(pieces):
        item_id = f"it_{idx}"
        items.append({
            "item_id": item_id,
            "type": "equipment",
            "key": gear_id,
            "slot": slot,
            "owner_id": owner_id,
            "qty": 1,
        })
        equipped[slot] = item_id
    (tmp_path / "inventory.json").write_text(
        json.dumps({
            "schema": "inventory_v1",
            "items": items,
            "equipped_by_player": {owner_id: equipped},
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )


def _recompute(tmp_path: Path, owner_id: str = "p1") -> dict:
    from game.alpha.heroes import _load, _recompute_modifiers_milli
    data = _load(str(tmp_path))
    hero = None
    for it in data.get("items") or []:
        if isinstance(it, dict) and str(it.get("owner_id") or "") == owner_id:
            hero = it
            break
    assert hero is not None
    return _recompute_modifiers_milli(hero, workdir=str(tmp_path))


# --------------------------------------------------------------------- #
# Content: set_bonuses shape.                                            #
# --------------------------------------------------------------------- #

def test_shipped_sets_each_have_two_and_three_piece_bonuses_v1() -> None:
    doc = json.loads(GEAR_PATH.read_text(encoding="utf-8"))
    sb = doc.get("set_bonuses") or {}
    for set_id in ("vanguard", "warden", "sovereign"):
        s = sb.get(set_id) or {}
        assert isinstance(s.get("two_piece"), list) and s["two_piece"], f"{set_id}.two_piece missing"
        assert isinstance(s.get("three_piece"), list) and s["three_piece"], f"{set_id}.three_piece missing"


def test_set_bonus_themes_track_piece_themes_v1() -> None:
    """Set bonus keys must align with the D2B piece-theme mapping —
    vanguard=damage, warden=hp+loss, sovereign=loot. A vanguard set
    bonus that grants loot would break the fantasy the individual
    vanguard pieces set up."""
    doc = json.loads(GEAR_PATH.read_text(encoding="utf-8"))
    sb = doc["set_bonuses"]
    ALLOWED = {
        "vanguard":  {"damage_mult_milli"},
        "warden":    {"hp_mult_milli", "losses_mult_milli"},
        "sovereign": {"loot_mult_milli"},
    }
    for set_id, allowed in ALLOWED.items():
        for tier in ("two_piece", "three_piece"):
            entries = sb.get(set_id, {}).get(tier) or []
            keys = {str(e.get("key") or "") for e in entries if isinstance(e, dict)}
            off = keys - allowed
            assert not off, (
                f"D4 THEME FAIL: {set_id}.{tier} contains off-theme keys {off}; "
                f"allowed={allowed}"
            )


def test_three_piece_bonus_strictly_stronger_than_two_piece_v1() -> None:
    """A wearer of 3 pieces gets 2p + 3p (stack), so 3p delta alone must
    be > 2p delta on the shared theme axis — otherwise a full set is
    a downgrade or a flat repeat of the 2-piece tier."""
    doc = json.loads(GEAR_PATH.read_text(encoding="utf-8"))
    sb = doc["set_bonuses"]
    for set_id, s in sb.items():
        if not isinstance(s, dict):
            continue
        tp = s.get("two_piece") or []
        thp = s.get("three_piece") or []
        two_by_key = {str(e["key"]): int(e["delta"]) for e in tp if isinstance(e, dict) and "key" in e and "delta" in e}
        three_by_key = {str(e["key"]): int(e["delta"]) for e in thp if isinstance(e, dict) and "key" in e and "delta" in e}
        for k, v_two in two_by_key.items():
            v_three = three_by_key.get(k)
            assert v_three is not None, (
                f"D4 STRUCTURE FAIL: {set_id}.three_piece missing shared key {k}"
            )
            # Losses key: negative deltas — "stronger" means more negative.
            better = (v_three < v_two) if k == "losses_mult_milli" else (v_three > v_two)
            assert better, (
                f"D4 SCALING FAIL: {set_id}.three_piece.{k}={v_three} is not "
                f"strictly stronger than .two_piece.{k}={v_two}"
            )


# --------------------------------------------------------------------- #
# Recompute end-to-end.                                                  #
# --------------------------------------------------------------------- #

def test_one_vanguard_piece_no_set_bonus_v1(tmp_path) -> None:
    """1 piece < 2 → no set bonus, only the piece's own combat_affixes."""
    _write_hero(tmp_path)
    _write_inventory_with_pieces(tmp_path, owner_id="p1",
                                 pieces=[("armor_vanguard_uncommon", "body")])
    mods = _recompute(tmp_path)
    # armor_vanguard_uncommon: damage +40 (D2B). No set bonus yet.
    assert mods.get("damage_mult_milli") == 40, mods


def test_two_vanguard_pieces_fires_two_piece_bonus_v1(tmp_path) -> None:
    """2 pieces of vanguard → 2p bonus fires. Damage becomes piece1 +
    piece2 + 2p bonus = 40 + 40 + 30 = 110."""
    _write_hero(tmp_path)
    _write_inventory_with_pieces(tmp_path, owner_id="p1", pieces=[
        ("armor_vanguard_uncommon",  "body"),
        ("helmet_vanguard_uncommon", "head"),
    ])
    mods = _recompute(tmp_path)
    assert mods.get("damage_mult_milli") == 40 + 40 + 30, mods


def test_three_vanguard_pieces_stacks_both_bonuses_v1(tmp_path) -> None:
    """3 pieces of vanguard → 2p + 3p bonuses BOTH apply (stack). Damage
    becomes 3 pieces + 2p bonus + 3p bonus = 40*3 + 30 + 80 = 230."""
    _write_hero(tmp_path)
    _write_inventory_with_pieces(tmp_path, owner_id="p1", pieces=[
        ("armor_vanguard_uncommon",  "body"),
        ("helmet_vanguard_uncommon", "head"),
        ("sword_vanguard_uncommon",  "weapon"),
    ])
    mods = _recompute(tmp_path)
    assert mods.get("damage_mult_milli") == 40 * 3 + 30 + 80, mods


def test_three_warden_pieces_stacks_hp_and_loss_v1(tmp_path) -> None:
    """Warden = hp + loss dual set. 3 pieces stacks piece deltas + both
    bonus tiers. Each piece: hp +48, loss -48. 2p bonus: hp +30, loss -30.
    3p bonus: hp +80, loss -80. Totals: hp = 48*3+30+80 = 254;
    loss = -48*3+(-30)+(-80) = -254."""
    _write_hero(tmp_path)
    _write_inventory_with_pieces(tmp_path, owner_id="p1", pieces=[
        ("armor_warden_rare",  "body"),
        ("helmet_warden_rare", "head"),
        ("sword_warden_rare",  "weapon"),
    ])
    mods = _recompute(tmp_path)
    assert mods.get("hp_mult_milli") == 48 * 3 + 30 + 80, mods
    assert mods.get("losses_mult_milli") == -(48 * 3 + 30 + 80), mods


def test_sovereign_full_set_loot_bonus_v1(tmp_path) -> None:
    """Sovereign = loot set. Legendary pieces at loot +280 each; 2p +80,
    3p +200. Full set: 280*3 + 80 + 200 = 1120."""
    _write_hero(tmp_path)
    _write_inventory_with_pieces(tmp_path, owner_id="p1", pieces=[
        ("armor_sovereign_legendary",  "body"),
        ("helmet_sovereign_legendary", "head"),
        ("sword_sovereign_legendary",  "weapon"),
    ])
    mods = _recompute(tmp_path)
    assert mods.get("loot_mult_milli") == 280 * 3 + 80 + 200, mods


def test_mixed_sets_get_no_bonus_v1(tmp_path) -> None:
    """One vanguard + one warden + one sovereign piece → each set has 1
    piece, no bonus for either. Only individual piece combat_affixes
    apply."""
    _write_hero(tmp_path)
    _write_inventory_with_pieces(tmp_path, owner_id="p1", pieces=[
        ("armor_vanguard_uncommon",  "body"),
        ("helmet_warden_rare",       "head"),
        ("sword_sovereign_legendary","weapon"),
    ])
    mods = _recompute(tmp_path)
    # Vanguard piece damage +40 alone; warden piece hp+48/loss-48 alone;
    # sovereign piece loot +280 alone. No set bonus keys present beyond
    # the piece deltas — assert the totals equal only-piece totals.
    assert mods.get("damage_mult_milli") == 40, mods
    assert mods.get("hp_mult_milli") == 48, mods
    assert mods.get("losses_mult_milli") == -48, mods
    assert mods.get("loot_mult_milli") == 280, mods


def test_recompute_is_exactly_once_stable_v1(tmp_path) -> None:
    """Recompute called twice on the same equipment produces identical
    modifiers — the regenerative rebuild is the exactly-once guarantee.
    Set bonuses don't accumulate on repeat calls."""
    _write_hero(tmp_path)
    _write_inventory_with_pieces(tmp_path, owner_id="p1", pieces=[
        ("armor_vanguard_uncommon", "body"),
        ("helmet_vanguard_uncommon", "head"),
        ("sword_vanguard_uncommon",  "weapon"),
    ])
    first = _recompute(tmp_path)
    second = _recompute(tmp_path)
    assert first == second, (first, second)


def test_two_piece_bonus_matches_a_vanguard_pair_over_a_single_v1(tmp_path) -> None:
    """Concrete strength check: 2 vanguard pieces (with 2p bonus) beats
    3 separate non-set pieces at the same rarity on damage — proves the
    set FEELS worth pursuing over loose gear."""
    # 2 vanguard pieces total damage = 40 + 40 + 30 (2p bonus) = 110.
    # 3 non-set uncommon damage pieces (sword_uncommon = 40; helmet_uncommon
    # is hp, not damage; armor_uncommon is loss/hp, not damage) → total damage 40.
    _write_hero(tmp_path)
    _write_inventory_with_pieces(tmp_path, owner_id="p1", pieces=[
        ("armor_vanguard_uncommon", "body"),
        ("helmet_vanguard_uncommon", "head"),
    ])
    two_van = _recompute(tmp_path)
    _write_inventory_with_pieces(tmp_path, owner_id="p1", pieces=[
        ("sword_uncommon",  "weapon"),   # damage +40
        ("armor_uncommon",  "body"),     # hp/loss dual, no damage
        ("helmet_uncommon", "head"),     # hp only, no damage
    ])
    three_loose = _recompute(tmp_path)
    assert two_van.get("damage_mult_milli", 0) > three_loose.get("damage_mult_milli", 0), (
        f"D4 SET-VS-LOOSE FAIL: 2 vanguard ({two_van.get('damage_mult_milli')}) does "
        f"not beat 3 uncommon loose pieces ({three_loose.get('damage_mult_milli')}) "
        f"on damage — the set has no reason to pursue."
    )
