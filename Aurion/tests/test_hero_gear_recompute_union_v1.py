"""LOCK (D2A, 2026-07-29): hero-gear recompute must union Path A + Path B
storage so a paperdoll piece equipped via the UI (EQUIP_GEAR → inventory.json)
actually reaches `hero.modifiers_milli`.

Pre-D2A pins that would have caught the shipped severance:
  1. equipping via EQUIP_GEAR wrote inventory.json.equipped_by_player but
     did NOT recompute → hero.modifiers_milli.damage_mult_milli stayed 0
     even with a damage-affix gear piece equipped;
  2. `_recompute_modifiers_milli` only read content/items/gear_v1.json.gear
     (3 village trinkets), never content/gear_v1.json.gear_templates (27
     paperdoll pieces) — so even a fixed EQUIP_GEAR would have written to
     a dead pipe.

This test locks the union: given a hero + an inventory.json with an
epic body piece equipped (per its combat_affixes on gear_templates), the
recompute produces the expected damage_mult_milli delta.

Consistency guard: any template whose paperdoll `affix` label mentions
one of the shipped affix categories (damage/hp/loss/loot) MUST also
declare a `combat_affixes` entry whose semantic key matches — a piece
that promises damage via label but delivers nothing (or a different
axis) via combat_affixes is a shipped lie to the player.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _write_hero(tmp_path: Path, *, owner_id: str = "p1", hero_id: str = "hero_p1",
                perks_owned=None) -> Path:
    doc = {
        "schema": "heroes_v1",
        "items": [{
            "hero_id": hero_id,
            "owner_id": owner_id,
            "class": "warrior",
            "level": 1,
            "xp": 0,
            "perks_owned": list(perks_owned or []),
            "inventory": [],
            "equipped": {},
            "modifiers_milli": {},
        }],
    }
    (tmp_path / "heroes.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return tmp_path


def _write_inventory_with_equipped(tmp_path: Path, *, owner_id: str, gear_id: str,
                                   slot: str, item_id: str = "it1") -> None:
    inv = {
        "schema": "inventory_v1",
        "items": [{
            "item_id": item_id,
            "type": "equipment",
            "key": gear_id,
            "slot": slot,
            "owner_id": owner_id,
            "qty": 1,
        }],
        "equipped_by_player": {owner_id: {slot: item_id}},
    }
    (tmp_path / "inventory.json").write_text(
        json.dumps(inv, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _recompute_from_disk(tmp_path: Path, owner_id: str = "p1") -> dict:
    from game.alpha.heroes import _load, _recompute_modifiers_milli
    data = _load(str(tmp_path))
    hero = None
    for it in data.get("items") or []:
        if isinstance(it, dict) and str(it.get("owner_id") or "") == owner_id:
            hero = it
            break
    assert hero is not None, "hero not found in heroes.json"
    return _recompute_modifiers_milli(hero, workdir=str(tmp_path))


def test_path_b_epic_body_gear_reaches_modifiers_milli_v1(tmp_path) -> None:
    """The critical D2A regression pin: equip an epic body piece via Path B
    (inventory.json), recompute, assert BOTH combat keys of that piece land.
    Pre-D2A the delta was ZERO — the recompute never saw the piece.
    D2B rebalanced armor_epic from a placeholder damage delta to the
    defensive body theme (hp +96, loss -96); this test tracks the current
    authoring."""
    _write_hero(tmp_path)
    _write_inventory_with_equipped(tmp_path, owner_id="p1", gear_id="armor_epic", slot="body")
    mods = _recompute_from_disk(tmp_path)
    assert mods.get("hp_mult_milli") == 96 and mods.get("losses_mult_milli") == -96, (
        f"D2A UNION FAIL: expected hp+96 / loss-96 from armor_epic body slot, "
        f"got modifiers_milli={mods}. Either the piece's combat_affixes were "
        f"removed, or the recompute lost its Path B union."
    )


def test_path_a_village_trinket_still_wires_v1(tmp_path) -> None:
    """Regression pin: Path A (heroes.json.inventory + content/items/gear_v1.json)
    must keep working after the union — village trinket delta on
    `production_wood_milli` still lands.
    """
    from game.alpha.heroes import _load, _save, _recompute_modifiers_milli
    _write_hero(tmp_path)
    data = _load(str(tmp_path))
    hero = data["items"][0]
    hero["inventory"] = [{
        "item_id": "trinket1",
        "type": "equipment",
        "key": "scout_lens_t1",   # exists in content/items/gear_v1.json.gear
    }]
    hero["equipped"] = {"trinket": "trinket1"}
    _save(str(tmp_path), data)
    mods = _recompute_from_disk(tmp_path)
    assert mods.get("production_wood_milli") == 50, (
        f"D2A UNION FAIL: Path A trinket delta lost, mods={mods}"
    )


def test_path_a_and_path_b_stack_additively_v1(tmp_path) -> None:
    """Both paths active simultaneously: production trinket (A) + epic
    body piece (B). Modifiers must contain BOTH sets of deltas, not one
    drowning the other. D2B: armor_epic body carries hp+96/loss-96."""
    from game.alpha.heroes import _load, _save
    _write_hero(tmp_path)
    data = _load(str(tmp_path))
    hero = data["items"][0]
    hero["inventory"] = [{
        "item_id": "trinket1",
        "type": "equipment",
        "key": "scout_lens_t1",
    }]
    hero["equipped"] = {"trinket": "trinket1"}
    _save(str(tmp_path), data)
    _write_inventory_with_equipped(tmp_path, owner_id="p1",
                                    gear_id="armor_epic", slot="body")
    mods = _recompute_from_disk(tmp_path)
    # Path A trinket → village production key.
    assert mods.get("production_wood_milli") == 50, mods
    # Path B armor_epic → hero combat keys.
    assert mods.get("hp_mult_milli") == 96, mods
    assert mods.get("losses_mult_milli") == -96, mods


def test_recompute_without_workdir_is_path_a_only_v1(tmp_path) -> None:
    """Spellcasting + other legacy callers pass no workdir. Path B must
    stay dormant so their behaviour is unchanged (even after D2B authored
    combat_affixes onto real templates)."""
    from game.alpha.heroes import _load, _save, _recompute_modifiers_milli
    _write_hero(tmp_path)
    data = _load(str(tmp_path))
    hero = data["items"][0]
    _save(str(tmp_path), data)
    _write_inventory_with_equipped(tmp_path, owner_id="p1",
                                    gear_id="armor_epic", slot="body")
    hero_mem = data["items"][0]
    mods = _recompute_modifiers_milli(hero_mem)  # no workdir
    assert mods == {}, (
        f"D2A REGRESSION: recompute without workdir must be Path A-only, "
        f"but got Path B mods={mods}"
    )


def test_missing_inventory_json_fails_open_v1(tmp_path) -> None:
    """Fail-open contract: if inventory.json is absent or unreadable,
    recompute keeps Path A behaviour rather than crashing."""
    from game.alpha.heroes import _load, _recompute_modifiers_milli
    _write_hero(tmp_path)
    data = _load(str(tmp_path))
    hero = data["items"][0]
    # No inventory.json written.
    mods = _recompute_modifiers_milli(hero, workdir=str(tmp_path))
    assert mods == {}, mods


def test_affix_label_vs_combat_affixes_consistency_v1() -> None:
    """Q2 (owner ack) consistency guard: if a template's paperdoll
    `affix` label points at damage/hp/loss/loot, its `combat_affixes` (if
    authored) must include a matching combat key. A `damage_boost` label
    with only `loot_mult_milli` in combat_affixes would be a lie to the
    player about what the piece does.

    Templates without `combat_affixes` are exempt (placeholder-authored
    or deferred to D2B). Templates with an unlabeled `affix: null` are
    also exempt.
    """
    doc = json.loads((ROOT / "game" / "content" / "gear_v1.json").read_text(encoding="utf-8"))
    templates = doc.get("gear_templates") or []
    affix_catalog = doc.get("affixes") or {}
    # Map affix name → the combat key the mechanic would express.
    _LABEL_TO_COMBAT_KEY = {
        "damage_boost": "damage_mult_milli",
        "hp_boost": "hp_mult_milli",
        "loot_boost": "loot_mult_milli",
        "loss_reduction": "losses_mult_milli",
    }
    offenders = []
    for t in templates:
        if not isinstance(t, dict):
            continue
        aff = t.get("affix")
        if not aff:
            continue
        ca = t.get("combat_affixes")
        if not isinstance(ca, list):
            continue  # not yet authored; skip until D2B lands the full set.
        expected_key = _LABEL_TO_COMBAT_KEY.get(str(aff))
        if not expected_key:
            offenders.append((t.get("id"), aff, "unknown affix label"))
            continue
        keys_in_ca = {
            str(entry.get("key") or "").strip()
            for entry in ca
            if isinstance(entry, dict)
        }
        if expected_key not in keys_in_ca:
            offenders.append((t.get("id"), aff, f"missing {expected_key} in combat_affixes"))
    assert not offenders, (
        "D2A CONSISTENCY FAIL: template affix label does not match "
        "combat_affixes semantics — the piece lies about its mechanic. "
        f"Offenders: {offenders}"
    )


def test_allow_gear_equip_flag_enabled_by_played_profile_v1(tmp_path) -> None:
    """D2A unlock: apply_played_world_profile must set
    world.params.allow_gear_equip=True so the EQUIP_GEAR strict gate can
    never fire in the played world."""
    # Seed a minimal world.json first (init_workdir would normally do this,
    # but the profile function must handle any existing world).
    (tmp_path / "world.json").write_text(
        json.dumps({"schema": "world_v0", "tick": 0, "params": {}}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "world_config.json").write_text(
        json.dumps({"schema": "world_config_v0"}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    from tools.apply_played_world_profile_v1 import (
        apply_played_world_profile,
        played_world_json_flags,
    )
    apply_played_world_profile(str(tmp_path))
    flags = played_world_json_flags(str(tmp_path))
    assert flags.get("allow_gear_equip") is True, flags
