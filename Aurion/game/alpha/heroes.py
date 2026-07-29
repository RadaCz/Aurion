from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


ALLOWED_CLASSES = {"warrior", "rogue", "mage"}
MAX_REST_TICKS = 200
STAT_KEYS = ("str", "dex", "int", "vit")
STAT_POINTS_PER_LEVEL = 2
MAX_STAT_ALLOCATION_PER_CMD = 25

def _owner_has_building(workdir: str, owner_id: str, building_key: str) -> bool:
    """Deterministic scan: does owner have at least one village with building >=1?"""
    oid = str(owner_id or "").strip()
    bk = str(building_key or "").strip()
    if not oid or not bk:
        return False
    try:
        vdoc = json.loads((Path(workdir) / "villages.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return False
    vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    if not isinstance(vmap, dict):
        return False
    for vid in sorted(vmap.keys()):
        v = vmap.get(vid)
        if not isinstance(v, dict):
            continue
        if str(v.get("owner_id") or "") != oid:
            continue
        b = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
        if int(b.get(bk, 0) or 0) >= 1:
            return True
    return False


def _level_from_xp(xp: int) -> int:
    try:
        x = int(xp or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        x = 0
    return max(1, 1 + (max(0, x) // 100))


def squad_slots_from_level(level: int) -> int:
    """Hero squad slots derived from level.

    Design (P50.4):
      slots = 2 + floor((level - 1) / 10)

    level 1-10 => 2
    level 11-20 => 3
    level 21-30 => 4
    level 31-40 => 5
    """
    try:
        lvl = int(level or 1)
    except (TypeError, ValueError):
        lvl = 1
    if lvl < 1:
        lvl = 1
    return 2 + max(0, (lvl - 1) // 10)


def _heroes_path(workdir: str) -> Path:
    return Path(workdir) / "heroes.json"


def _load(workdir: str) -> Dict[str, Any]:
    p = _heroes_path(workdir)
    if not p.exists():
        return {"schema": "heroes_v1", "items": []}
    obj = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        return {"schema": "heroes_v1", "items": []}
    obj.setdefault("schema", "heroes_v1")
    if not isinstance(obj.get("items"), list):
        obj["items"] = []
    # Normalize schema fields for forward-compat.
    for it in obj.get("items") or []:
        if not isinstance(it, dict):
            continue
        # Ensure stats keys exist.
        if not isinstance(it.get("stats"), dict):
            it["stats"] = {}
        for sk in STAT_KEYS:
            if sk not in it["stats"]:
                it["stats"][sk] = 0
        # Base + allocated stats for P50.4.
        if not isinstance(it.get("base_stats"), dict):
            # Back-compat: if base_stats missing, treat current stats as base.
            it["base_stats"] = dict(it.get("stats") or {})
        if not isinstance(it.get("allocated_stats"), dict):
            it["allocated_stats"] = {k: 0 for k in STAT_KEYS}
        # Ensure keys exist.
        for sk in STAT_KEYS:
            if sk not in it["base_stats"]:
                it["base_stats"][sk] = 0
            if sk not in it["allocated_stats"]:
                it["allocated_stats"][sk] = 0
        if not isinstance(it.get("inventory"), list):
            it["inventory"] = []
        if not isinstance(it.get("shards"), dict):
            it["shards"] = {}
        if "fatigue" not in it:
            it["fatigue"] = 0
        if "wounds" not in it:
            it["wounds"] = 0
        if not isinstance(it.get("salvage_results"), dict):
            it["salvage_results"] = {}
        if not isinstance(it.get("craft_results"), dict):
            it["craft_results"] = {}
        # P42: hero XP/level (level is derived from xp; stored for convenience)
        try:
            it["xp"] = int(it.get("xp") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            it["xp"] = 0
        it["level"] = _level_from_xp(int(it.get("xp") or 0))
        # Derived (stored for UI convenience; deterministic).
        it["squad_slots"] = squad_slots_from_level(int(it.get("level") or 1))
        # Stat points bookkeeping.
        total_pts = max(0, (int(it.get("level") or 1) - 1) * int(STAT_POINTS_PER_LEVEL))
        spent = 0
        for sk in STAT_KEYS:
            try:
                spent += int((it.get("allocated_stats") or {}).get(sk) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                spent += 0
        if spent < 0:
            spent = 0
        if spent > total_pts:
            # Clamp in case of legacy corruption.
            spent = total_pts
        it["stat_points_total"] = int(total_pts)
        it["stat_points_spent"] = int(spent)
        it["stat_points_unspent"] = int(total_pts - spent)
        # Ensure stats == base + allocated (deterministic).
        st = it.get("stats") if isinstance(it.get("stats"), dict) else {}
        bs = it.get("base_stats") if isinstance(it.get("base_stats"), dict) else {}
        al = it.get("allocated_stats") if isinstance(it.get("allocated_stats"), dict) else {}
        for sk in STAT_KEYS:
            try:
                st[sk] = int(bs.get(sk) or 0) + int(al.get(sk) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                st[sk] = int(bs.get(sk) or 0)
        it["stats"] = st
        # Normalize cooldown/equipment fields
        _normalize_spell_cooldowns(it)
        _normalize_equipped(it)
    return obj


def _save(workdir: str, data: Dict[str, Any]) -> None:
    p = _heroes_path(workdir)
    try:
        from aurion_core.canonical_json import canonical_dumps
        p.write_text(canonical_dumps(data) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        p.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def _default_stats_for(owner_id: str) -> Dict[str, int]:
    # Deterministic, simple. (Later we can make this seed-based.)
    return {"str": 2, "dex": 1, "int": 1, "vit": 1}


def get_hero(workdir: str, owner_id: str) -> Optional[Dict[str, Any]]:
    hero_id = f"hero_{owner_id}"
    data = _load(workdir)
    for it in data.get("items") or []:
        if isinstance(it, dict) and it.get("hero_id") == hero_id:
            return it
    return None


def apply_hero_create(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str) -> Dict[str, Any]:
    owner = str(cmd.get("player_id") or "").strip()
    payload = cmd.get("payload") or {}
    hero_class = str(payload.get("class") or "warrior").strip().lower()
    if hero_class not in ALLOWED_CLASSES:
        return {"ok": False, "code": "HERO_CLASS_INVALID", "detail": hero_class}

    hero_id = f"hero_{owner}"
    data = _load(workdir)

    for it in data["items"]:
        if isinstance(it, dict) and it.get("hero_id") == hero_id:
            return {"ok": True, "hero_id": hero_id, "idempotent": True}

    data["items"].append(
        {
            "hero_id": hero_id,
            "owner_id": owner,
            "class": hero_class,
            "xp": 0,
            "level": 1,
            "base_stats": _default_stats_for(owner),
            "allocated_stats": {k: 0 for k in STAT_KEYS},
            "stats": _default_stats_for(owner),
            "squad_slots": squad_slots_from_level(1),
            "stat_points_total": 0,
            "stat_points_spent": 0,
            "stat_points_unspent": 0,
            "fatigue": 0,
            "wounds": 0,
            # P36: inventory MVP0
            "inventory": [],
            "shards": {},
            "salvage_results": {},
            "craft_results": {},
            # Magic v1
            "spellbook": [],
            "spell_loadout": [],
            "spell_cooldowns": {},
            # Equipment v1 (fixed affixes)
            "equipped": {},
            # Perks v1 (B sprint): deterministic identity without a tree.
            "perks_owned": [],
            "perk_points_spent": 0,
            # Aggregated hero-only modifiers (milli = 1000 == 1.0x).
            "modifiers_milli": {},
        }
    )
    _save(workdir, data)
    return {"ok": True, "hero_id": hero_id, "idempotent": False}


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _load_json_file(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    obj = json.loads(path.read_text(encoding="utf-8"))
    return obj if isinstance(obj, dict) else {}


def _load_perks_doc() -> Dict[str, Any]:
    return _load_json_file(_repo_root() / "game" / "content" / "heroes" / "perks_v1.json")


def _load_gear_doc() -> Dict[str, Any]:
    return _load_json_file(_repo_root() / "game" / "content" / "items" / "gear_v1.json")


def _load_hero_gear_templates_doc() -> Dict[str, Any]:
    """D2A: game/content/gear_v1.json holds the 27 paperdoll templates the
    dungeon drop path mints. It's a separate file from _load_gear_doc()'s
    3-trinket village source; the union recompute below reads both so a
    dropped-then-equipped epic piece actually reaches hero.modifiers_milli.
    """
    return _load_json_file(_repo_root() / "game" / "content" / "gear_v1.json")


def _load_spells_doc() -> Dict[str, Any]:
    return _load_json_file(_repo_root() / "game" / "content" / "magic" / "spells_v1.json")


def _normalize_spell_cooldowns(hero: Dict[str, Any]) -> Dict[str, int]:
    cd = hero.get("spell_cooldowns")
    if not isinstance(cd, dict):
        cd = {}
        hero["spell_cooldowns"] = cd
    # ensure int values
    out: Dict[str, int] = {}
    for k, v in sorted(cd.items(), key=lambda kv: str(kv[0])):
        key = str(k or "").strip()
        if not key:
            continue
        try:
            out[key] = int(v or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            out[key] = 0
    hero["spell_cooldowns"] = out
    return out


def _normalize_equipped(hero: Dict[str, Any]) -> Dict[str, str]:
    eq = hero.get("equipped")
    if not isinstance(eq, dict):
        eq = {}
        hero["equipped"] = eq
    out: Dict[str, str] = {}
    for slot, item_id in sorted(eq.items(), key=lambda kv: str(kv[0])):
        s = str(slot or "").strip().lower()
        iid = str(item_id or "").strip()
        if not s or not iid:
            continue
        out[s] = iid
    hero["equipped"] = out
    return out


def _inventory_find(hero: Dict[str, Any], item_id: str) -> Optional[Dict[str, Any]]:
    inv = hero.get("inventory")
    if not isinstance(inv, list):
        return None
    for it in inv:
        if isinstance(it, dict) and str(it.get("item_id") or "") == item_id:
            return it
    return None


def _inventory_consume_one(hero: Dict[str, Any], item_type: str, key: str) -> bool:
    inv = hero.get("inventory")
    if not isinstance(inv, list):
        return False
    for it in inv:
        if not isinstance(it, dict):
            continue
        if str(it.get("type") or "") != str(item_type):
            continue
        if str(it.get("key") or "") != str(key):
            continue
        try:
            qty = int(it.get("qty") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            qty = 0
        if qty <= 0:
            continue
        it["qty"] = int(qty - 1)
        return True
    return False


def _aggregate_affix_list(out: Dict[str, int], affixes: Any) -> None:
    """Fold a list of {type, key, delta} entries into `out`. Accepts both
    village_modifier_milli (production keys, defense_milli, ...) and
    hero_combat_modifier_milli (hp/damage/losses/loot_mult_milli). Anything
    else is skipped."""
    if not isinstance(affixes, list):
        return
    for a in affixes:
        if not isinstance(a, dict):
            continue
        atype = str(a.get("type") or "")
        if atype not in ("village_modifier_milli", "hero_combat_modifier_milli"):
            continue
        mk = str(a.get("key") or "").strip()
        if not mk:
            continue
        try:
            val = int(a.get("delta") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            val = 0
        if val != 0:
            out[mk] = int(out.get(mk, 0) or 0) + int(val)


def _recompute_modifiers_milli(
    hero: Dict[str, Any],
    *,
    workdir: Optional[str] = None,
) -> Dict[str, int]:
    """Recompute hero.modifiers_milli from perks + equipped gear.

    Deterministic: reads content files; ignores existing modifiers_milli.

    D2A (2026-07-29): the equipped-gear walk now UNIONS two storage paths:

      Path A — heroes.json: `hero.equipped {slot: item_id}` + `hero.inventory[]`.
               Gear defs live in content/items/gear_v1.json.gear (village
               trinkets today). This is the original spellcasting/heroes.py
               HERO_EQUIP_ITEM flow.

      Path B — inventory.json (workdir-scoped, only read when `workdir` is
               provided): `equipped_by_player[owner_id] {slot: item_id}` +
               `items[]`. Gear defs live in content/gear_v1.json.gear_templates
               (the 27 paperdoll templates the dungeon drop path mints). This
               is what the UI's EQUIP_GEAR (tick_runner.py:10583) writes to.

    Both paths merge into the same `hero.modifiers_milli`. Same aggregation
    rule for both (`_aggregate_affix_list`). If a slot appears in both Path
    A and Path B (shouldn't in practice; different item pools), the affixes
    stack additively — a slot double-equip would be surfaced by a per-slot
    dedupe test rather than silently ignored.
    """
    perks_doc = _load_perks_doc()
    gear_doc = _load_gear_doc()
    perks = perks_doc.get("perks") if isinstance(perks_doc.get("perks"), dict) else {}
    gear = gear_doc.get("gear") if isinstance(gear_doc.get("gear"), dict) else {}

    out: Dict[str, int] = {}

    # Perks — D3 (2026-07-29): accept-set extended so damage / tank paths
    # can author `hero_combat_modifier_milli` effects (damage_mult_milli,
    # hp_mult_milli, losses_mult_milli) alongside the classic village
    # economy modifiers. Same aggregation rule for both types — deltas
    # fold into `out` under the effect's `key`. spell_modifier_int and
    # player_modifier_int stay handled by their own consumers (spell
    # cooldowns, scan radius); they never feed battle_v1 and remain
    # excluded here.
    owned = hero.get("perks_owned") if isinstance(hero.get("perks_owned"), list) else []
    for pk in owned:
        pdef = perks.get(str(pk)) if isinstance(perks, dict) else None
        if not isinstance(pdef, dict):
            continue
        effs = pdef.get("effects") if isinstance(pdef.get("effects"), list) else []
        for e in effs:
            if not isinstance(e, dict):
                continue
            if str(e.get("type") or "") not in ("village_modifier_milli", "hero_combat_modifier_milli"):
                continue
            k = str(e.get("key") or "").strip()
            if not k:
                continue
            try:
                delta = int(e.get("delta") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                delta = 0
            if delta != 0:
                out[k] = int(out.get(k, 0) or 0) + int(delta)

    # Path A — heroes.json-scoped equipped gear.
    eq = _normalize_equipped(hero)
    for slot, item_id in sorted(eq.items(), key=lambda kv: kv[0]):
        inv_item = _inventory_find(hero, str(item_id))
        if not isinstance(inv_item, dict):
            continue
        if str(inv_item.get("type") or "") != "equipment":
            continue
        key = str(inv_item.get("key") or "").strip()
        if not key:
            continue
        gdef = gear.get(key) if isinstance(gear, dict) else None
        if not isinstance(gdef, dict):
            continue
        _aggregate_affix_list(out, gdef.get("affixes"))

    # Path B — inventory.json (workdir-scoped) via game/gear/hero_gear_state_v1.
    # Gear defs live in content/gear_v1.json.gear_templates. Aggregates the
    # additive `combat_affixes` list (D2A schema, per Q2 owner ack — additive
    # alongside the paperdoll `affix: <str>` label).
    #
    # D4 (2026-07-29): also counts equipped set pieces per set-id and, when a
    # threshold is crossed, folds the corresponding `set_bonuses` entry into
    # `out`. 2-piece and 3-piece bonuses STACK additively — a 3-piece
    # wearer receives BOTH tiers (the two_piece + three_piece deltas), so a
    # full set delivers a legible power spike over any 2-piece subset.
    # Recompute is regenerative (rebuilds `out` from scratch every call), so
    # calling it multiple times per tick never doubles the bonus — that's
    # the exactly-once guarantee for the mint side.
    owner_id = str(hero.get("owner_id") or "").strip()
    if workdir and owner_id:
        try:
            inv_path = Path(str(workdir)) / "inventory.json"
            if inv_path.exists():
                inv_doc = _load_json_file(inv_path)
                # Import the state helpers only when reading Path B — keeps the
                # spellcasting caller (which never passes workdir) free of the
                # game/gear dependency.
                from game.gear.hero_gear_state_v1 import equipped_map, _items_by_id
                eq_pb = equipped_map(inv_doc, owner_id) if isinstance(inv_doc, dict) else {}
                items_by_id = _items_by_id(inv_doc) if isinstance(inv_doc, dict) else {}
                tpl_doc = _load_hero_gear_templates_doc()
                tpl_list = tpl_doc.get("gear_templates") if isinstance(tpl_doc.get("gear_templates"), list) else []
                tpl_by_id: Dict[str, Dict[str, Any]] = {}
                for t in tpl_list:
                    if isinstance(t, dict):
                        tid = str(t.get("id") or "").strip()
                        if tid:
                            tpl_by_id[tid] = t
                # Track which sets are represented + how many pieces each.
                set_counts: Dict[str, int] = {}
                for slot, item_id in sorted(eq_pb.items(), key=lambda kv: kv[0]):
                    if not item_id:
                        continue
                    it = items_by_id.get(str(item_id))
                    if not isinstance(it, dict):
                        continue
                    if str(it.get("owner_id") or "") != owner_id:
                        continue
                    key = str(it.get("key") or "").strip()
                    if not key:
                        continue
                    tpl = tpl_by_id.get(key)
                    if not isinstance(tpl, dict):
                        continue
                    _aggregate_affix_list(out, tpl.get("combat_affixes"))
                    set_id = str(tpl.get("set") or "").strip()
                    if set_id:
                        set_counts[set_id] = set_counts.get(set_id, 0) + 1
                # D4 set-bonus fold. Read bonuses from content and apply the
                # 2-piece bonus at count >= 2, then the 3-piece bonus at
                # count >= 3 (stacking additively).
                set_bonus_defs = tpl_doc.get("set_bonuses") if isinstance(tpl_doc.get("set_bonuses"), dict) else {}
                for set_id in sorted(set_counts.keys()):
                    count = set_counts[set_id]
                    if count < 2:
                        continue
                    bdef = set_bonus_defs.get(set_id) if isinstance(set_bonus_defs, dict) else None
                    if not isinstance(bdef, dict):
                        continue
                    _aggregate_affix_list(out, bdef.get("two_piece"))
                    if count >= 3:
                        _aggregate_affix_list(out, bdef.get("three_piece"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, ImportError):
            # Fail-open: an unreadable inventory.json leaves Path B empty; the
            # existing Path A + perks aggregation is preserved.
            pass

    hero["modifiers_milli"] = out
    return out


def get_owner_village_modifiers_milli(workdir: str, owner_id: str) -> Dict[str, int]:
    hero = get_hero(workdir, owner_id)
    if not isinstance(hero, dict):
        return {}
    _normalize_equipped(hero)
    _normalize_spell_cooldowns(hero)
    # D2A: village-modifier readout unions Path A + Path B so gear equipped
    # via the UI (EQUIP_GEAR) is reflected in village production the same
    # tick — otherwise a paperdoll piece with a production affix would be
    # dropped by this projection.
    return dict(_recompute_modifiers_milli(hero, workdir=workdir))


def apply_hero_equip_item(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str) -> Dict[str, Any]:
    owner = str(cmd.get("player_id") or "").strip()
    payload = cmd.get("payload") or {}
    hero_id = str(payload.get("hero_id") or "").strip()
    item_id = str(payload.get("item_id") or "").strip()
    slot = str(payload.get("slot") or "").strip().lower()
    if not hero_id or not item_id or not slot:
        return {"ok": False, "code": "EQUIP_BAD_PAYLOAD"}

    data = _load(workdir)
    hero: Optional[Dict[str, Any]] = None
    for it in data.get("items") or []:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
            hero = it
            break
    if not isinstance(hero, dict):
        return {"ok": False, "code": "HERO_NOT_FOUND"}
    if str(hero.get("owner_id") or "") != owner:
        return {"ok": False, "code": "HERO_NOT_OWNED"}

    # Sprint D: optional academy gate for hero actions (spells).
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    d_enabled = bool((params.get("buildings_d_enabled") or False)) if isinstance(params, dict) else False
    require_academy = bool((params.get("academy_required_for_hero_actions") or False)) if isinstance(params, dict) else False
    if d_enabled and require_academy:
        if not _owner_has_building(workdir, owner, "academy"):
            return {"ok": False, "code": "ACADEMY_REQUIRED"}

    gear_doc = _load_gear_doc()
    gear = gear_doc.get("gear") if isinstance(gear_doc.get("gear"), dict) else {}

    inv_item = _inventory_find(hero, item_id)
    if not isinstance(inv_item, dict):
        return {"ok": False, "code": "ITEM_NOT_IN_INVENTORY"}
    if str(inv_item.get("type") or "") != "equipment":
        return {"ok": False, "code": "ITEM_TYPE_NOT_EQUIPMENT"}
    item_key = str(inv_item.get("key") or "").strip()
    gdef = gear.get(item_key) if isinstance(gear, dict) else None
    if not isinstance(gdef, dict):
        return {"ok": False, "code": "GEAR_DEF_MISSING", "detail": item_key}
    expected_slot = str(gdef.get("slot") or "").strip().lower()
    if expected_slot and expected_slot != slot:
        return {"ok": False, "code": "GEAR_SLOT_MISMATCH", "detail": {"expected": expected_slot, "got": slot}}

    eq = _normalize_equipped(hero)
    eq[slot] = item_id
    hero["equipped"] = eq
    # D2A: pass workdir so Path B (inventory.json.equipped_by_player) also
    # feeds into modifiers_milli — a mixed load-out (village trinket in Path A
    # + paperdoll piece in Path B) unions cleanly.
    _recompute_modifiers_milli(hero, workdir=workdir)
    _save(workdir, data)
    return {"ok": True, "hero_id": hero_id, "slot": slot, "item_id": item_id, "item_key": item_key, "modifiers_milli": hero.get("modifiers_milli")}


def apply_hero_unequip_slot(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str) -> Dict[str, Any]:
    owner = str(cmd.get("player_id") or "").strip()
    payload = cmd.get("payload") or {}
    hero_id = str(payload.get("hero_id") or "").strip()
    slot = str(payload.get("slot") or "").strip().lower()
    if not hero_id or not slot:
        return {"ok": False, "code": "UNEQUIP_BAD_PAYLOAD"}

    data = _load(workdir)
    hero: Optional[Dict[str, Any]] = None
    for it in data.get("items") or []:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
            hero = it
            break
    if not isinstance(hero, dict):
        return {"ok": False, "code": "HERO_NOT_FOUND"}
    if str(hero.get("owner_id") or "") != owner:
        return {"ok": False, "code": "HERO_NOT_OWNED"}

    eq = _normalize_equipped(hero)
    removed = eq.pop(slot, "")
    hero["equipped"] = eq
    # D2A: same Path A/Path B union so unequip on Path A doesn't drop a Path B piece.
    _recompute_modifiers_milli(hero, workdir=workdir)
    _save(workdir, data)
    return {"ok": True, "hero_id": hero_id, "slot": slot, "item_id": removed, "modifiers_milli": hero.get("modifiers_milli")}


def apply_hero_cast_spell(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str) -> Dict[str, Any]:
    """Cast a spell outside battle.

    Returns a dict with `spell_effect` describing what tick_runner must apply to villages/world.
    Hero persistence (cooldowns + inventory consumption) happens here.
    """
    owner = str(cmd.get("player_id") or "").strip()
    payload = cmd.get("payload") or {}
    hero_id = str(payload.get("hero_id") or "").strip()
    spell_key = str(payload.get("spell_key") or "").strip()
    target_village_id = str(payload.get("target_village_id") or "").strip()
    if not hero_id or not spell_key:
        return {"ok": False, "code": "SPELL_BAD_PAYLOAD"}

    data = _load(workdir)
    hero: Optional[Dict[str, Any]] = None
    for it in data.get("items") or []:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
            hero = it
            break
    if not isinstance(hero, dict):
        return {"ok": False, "code": "HERO_NOT_FOUND"}
    if str(hero.get("owner_id") or "") != owner:
        return {"ok": False, "code": "HERO_NOT_OWNED"}

    spellbook = hero.get("spellbook") if isinstance(hero.get("spellbook"), list) else []
    loadout = hero.get("spell_loadout") if isinstance(hero.get("spell_loadout"), list) else []
    if spell_key not in spellbook:
        return {"ok": False, "code": "SPELL_NOT_LEARNED", "detail": spell_key}
    if spell_key not in loadout:
        return {"ok": False, "code": "SPELL_NOT_IN_LOADOUT", "detail": spell_key}

    spells_doc = _load_spells_doc()
    spells = spells_doc.get("spells") if isinstance(spells_doc.get("spells"), dict) else {}
    sdef = spells.get(spell_key) if isinstance(spells, dict) else None
    if not isinstance(sdef, dict):
        return {"ok": False, "code": "SPELL_DEF_MISSING", "detail": spell_key}

    tick = int(world.get("tick", 0) or 0)
    cd = _normalize_spell_cooldowns(hero)
    until = int(cd.get(spell_key, 0) or 0)
    if tick < until:
        return {"ok": False, "code": "SPELL_COOLDOWN", "detail": {"now": tick, "until": until}}

    scroll_key = str(sdef.get("scroll_key") or "").strip()
    if scroll_key:
        ok = _inventory_consume_one(hero, "scroll", scroll_key)
        if not ok:
            return {"ok": False, "code": "SPELL_SCROLL_MISSING", "detail": scroll_key}

    cooldown_ticks = int(sdef.get("cooldown_ticks") or 0)
    if cooldown_ticks < 0:
        return {"ok": False, "code": "SPELL_COOLDOWN_NEGATIVE"}
    cd[spell_key] = int(tick + cooldown_ticks)
    hero["spell_cooldowns"] = cd

    # Recompute modifiers in case spells interact with perks/gear later.
    _recompute_modifiers_milli(hero)
    _save(workdir, data)

    effect_type = str(sdef.get("effect") or "")
    payload_def = sdef.get("payload") if isinstance(sdef.get("payload"), dict) else {}
    return {
        "ok": True,
        "hero_id": hero_id,
        "spell_key": spell_key,
        "cooldown_until_tick": cd.get(spell_key),
        "spell_effect": {
            "type": effect_type,
            "target_village_id": target_village_id,
            "payload": payload_def,
        },
    }


def apply_hero_buy_perk(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str) -> Dict[str, Any]:
    """Buy a hero perk.

    Deterministic rules:
    - perk must exist in game/content/heroes/perks_v1.json
    - class_gate + requires_level enforced
    - points budget: total = max((level - 1), perk_points_earned), spent tracked in hero.perk_points_spent
    """
    owner = str(cmd.get("player_id") or "").strip()
    payload = cmd.get("payload") or {}
    perk_key = str(payload.get("perk_key") or "").strip()
    if not perk_key:
        return {"ok": False, "code": "PERK_KEY_MISSING"}

    hero_id = f"hero_{owner}"
    data = _load(workdir)
    hero: Optional[Dict[str, Any]] = None
    for it in data.get("items") or []:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
            hero = it
            break
    if not isinstance(hero, dict):
        return {"ok": False, "code": "HERO_NOT_FOUND"}

    # Sprint D: optional academy gate for perks.
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    d_enabled = bool((params.get("buildings_d_enabled") or False)) if isinstance(params, dict) else False
    require_academy = bool((params.get("academy_required_for_perks") or False)) if isinstance(params, dict) else False
    if d_enabled and require_academy:
        if not _owner_has_building(workdir, owner, "academy"):
            return {"ok": False, "code": "ACADEMY_REQUIRED"}

    # Load perks content (repo file, deterministic)
    try:
        perks_path = Path(__file__).resolve().parents[1] / "content" / "heroes" / "perks_v1.json"
        perks_doc = json.loads(perks_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        return {"ok": False, "code": "PERKS_CONTENT_LOAD_FAILED", "detail": str(e)}
    perks_map = perks_doc.get("perks") if isinstance(perks_doc, dict) else None
    if not isinstance(perks_map, dict) or perk_key not in perks_map:
        return {"ok": False, "code": "PERK_UNKNOWN", "detail": perk_key}

    perk = perks_map.get(perk_key)
    if not isinstance(perk, dict):
        return {"ok": False, "code": "PERK_INVALID", "detail": perk_key}

    hero_class = str(hero.get("class") or "").strip().lower()
    gate = perk.get("class_gate")
    if isinstance(gate, list):
        allowed = [str(x).strip().lower() for x in gate if isinstance(x, str)]
        if allowed and hero_class not in allowed:
            return {"ok": False, "code": "PERK_CLASS_BLOCKED", "detail": hero_class}

    level = int(hero.get("level") or 1)
    req_lvl = int(perk.get("requires_level") or 1)
    if level < req_lvl:
        return {"ok": False, "code": "PERK_LEVEL_BLOCKED", "detail": {"level": level, "requires": req_lvl}}

    owned = hero.get("perks_owned")
    if not isinstance(owned, list):
        owned = []
        hero["perks_owned"] = owned
    if perk_key in [str(x) for x in owned]:
        return {"ok": False, "code": "PERK_ALREADY_OWNED", "detail": perk_key}

    spent = int(hero.get("perk_points_spent") or 0)
    cost = int(perk.get("cost_points") or 0)
    if cost <= 0:
        return {"ok": False, "code": "PERK_COST_INVALID", "detail": perk_key}
    try:
        earned = int(hero.get("perk_points_earned") or 0)
    except (ValueError, TypeError):
        earned = 0
    total = max(0, level - 1, earned)
    if spent + cost > total:
        return {"ok": False, "code": "PERK_POINTS_EXCEEDED", "detail": {"spent": spent, "cost": cost, "total": total}}

    owned.append(perk_key)
    hero["perk_points_spent"] = spent + cost

    # Deterministic: recompute aggregated modifiers from perks+gear.
    _recompute_modifiers_milli(hero)

    _save(workdir, data)
    return {"ok": True, "hero_id": hero_id, "perk_key": perk_key, "perk_points_spent": hero.get("perk_points_spent"), "perk_points_total": total}


def apply_hero_allocate_stats(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str) -> Dict[str, Any]:
    """Allocate hero stat points.

    Payload:
      {"hero_id": "hero_<player>", "alloc": {"str": 1, "dex": 2}}

    Deterministic rules:
    - only positive allocations
    - cannot exceed unspent stat points (derived from level)
    - updates allocated_stats and derived stats
    """
    owner = str(cmd.get("player_id") or "").strip()
    payload = cmd.get("payload") or {}
    hero_id = str(payload.get("hero_id") or f"hero_{owner}").strip()
    if hero_id != f"hero_{owner}":
        return {"ok": False, "code": "HERO_NOT_OWNER", "detail": hero_id}

    alloc = payload.get("alloc")
    if not isinstance(alloc, dict):
        return {"ok": False, "code": "ALLOC_INVALID", "detail": "alloc"}

    # Normalize alloc.
    norm_alloc: Dict[str, int] = {}
    total_add = 0
    for k, v in alloc.items():
        sk = str(k or "").strip().lower()
        if sk not in STAT_KEYS:
            continue
        try:
            n = int(v or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            n = 0
        if n <= 0:
            continue
        if n > MAX_STAT_ALLOCATION_PER_CMD:
            n = MAX_STAT_ALLOCATION_PER_CMD
        norm_alloc[sk] = int(n)
        total_add += int(n)
    if total_add <= 0:
        return {"ok": False, "code": "ALLOC_EMPTY", "detail": "no_positive"}

    data = _load(workdir)
    for it in data.get("items") or []:
        if not isinstance(it, dict):
            continue
        if str(it.get("hero_id") or "") != hero_id:
            continue

        # Unspent points is already normalized by _load.
        unspent = int(it.get("stat_points_unspent") or 0)
        if total_add > unspent:
            return {"ok": False, "code": "ALLOC_EXCEEDS_UNSPENT", "detail": {"requested": total_add, "unspent": unspent}}

        al = it.get("allocated_stats") if isinstance(it.get("allocated_stats"), dict) else {k: 0 for k in STAT_KEYS}
        for sk, add in norm_alloc.items():
            al[sk] = int(al.get(sk) or 0) + int(add)
        it["allocated_stats"] = al

        # Re-run normalization for derived fields.
        it["level"] = _level_from_xp(int(it.get("xp") or 0))
        it["squad_slots"] = squad_slots_from_level(int(it.get("level") or 1))
        total_pts = max(0, (int(it.get("level") or 1) - 1) * int(STAT_POINTS_PER_LEVEL))
        spent = 0
        for sk in STAT_KEYS:
            try:
                spent += int((it.get("allocated_stats") or {}).get(sk) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                spent += 0
        if spent < 0:
            spent = 0
        if spent > total_pts:
            spent = total_pts
        it["stat_points_total"] = int(total_pts)
        it["stat_points_spent"] = int(spent)
        it["stat_points_unspent"] = int(total_pts - spent)

        # Update total stats.
        st = it.get("stats") if isinstance(it.get("stats"), dict) else {}
        bs = it.get("base_stats") if isinstance(it.get("base_stats"), dict) else {}
        for sk in STAT_KEYS:
            st[sk] = int(bs.get(sk) or 0) + int((it.get("allocated_stats") or {}).get(sk) or 0)
        it["stats"] = st

        _save(workdir, data)
        return {
            "ok": True,
            "hero_id": hero_id,
            "allocated": norm_alloc,
            "stat_points_unspent": int(it.get("stat_points_unspent") or 0),
            "stats": it.get("stats"),
            "squad_slots": int(it.get("squad_slots") or 0),
        }

    return {"ok": False, "code": "HERO_NOT_FOUND", "detail": hero_id}


def apply_hero_set_class(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str) -> Dict[str, Any]:
    owner = str(cmd.get("player_id") or "").strip()
    payload = cmd.get("payload") or {}
    hero_class = str(payload.get("class") or "").strip().lower()
    if hero_class not in ALLOWED_CLASSES:
        return {"ok": False, "code": "HERO_CLASS_INVALID", "detail": hero_class}

    hero_id = f"hero_{owner}"
    data = _load(workdir)
    for it in data["items"]:
        if isinstance(it, dict) and it.get("hero_id") == hero_id:
            it["class"] = hero_class
            _save(workdir, data)
            return {"ok": True, "hero_id": hero_id}
    return {"ok": False, "code": "HERO_NOT_FOUND", "detail": hero_id}


def apply_fatigue_regen(workdir: str, tick: int, every_ticks: int, amount: int) -> Dict[str, Any]:
    """Deterministically regen hero fatigue on tick boundary.

    This is tick-only state mutation. No randomness, no wall-clock.
    """
    et = int(every_ticks or 0)
    amt = int(amount or 0)
    if et <= 0 or amt <= 0:
        return {"ok": True, "applied": False}
    if int(tick) % et != 0:
        return {"ok": True, "applied": False}

    data = _load(workdir)
    changed = False
    for it in data.get("items") or []:
        if not isinstance(it, dict):
            continue
        cur = int(it.get("fatigue") or 0)
        if cur > 0:
            it["fatigue"] = max(0, cur - amt)
            changed = True
    if changed:
        _save(workdir, data)
    return {"ok": True, "applied": changed}


def apply_hero_rest(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str) -> Dict[str, Any]:
    """DEV/Alpha helper: reduce fatigue by spending 'rest ticks'.

    This is still tick-bound (command processed on tick). It does not use RNG.
    """
    owner = str(cmd.get("player_id") or "").strip()
    payload = cmd.get("payload") or {}
    try:
        ticks = int(payload.get("ticks") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        ticks = 0
    if ticks <= 0 or ticks > MAX_REST_TICKS:
        return {"ok": False, "code": "HERO_REST_INVALID", "detail": ticks}

    hero_id = f"hero_{owner}"
    data = _load(workdir)
    for it in data.get("items") or []:
        if isinstance(it, dict) and it.get("hero_id") == hero_id:
            cur = int(it.get("fatigue") or 0)
            it["fatigue"] = max(0, cur - ticks)
            wounds = int(it.get("wounds") or 0)
            heal = max(0, int(ticks) // 20)
            if wounds > 0 and heal == 0:
                heal = 1
            it["wounds"] = max(0, wounds - heal)
            _save(workdir, data)
            return {
                "ok": True,
                "hero_id": hero_id,
                "rested_ticks": ticks,
                "fatigue": int(it.get("fatigue") or 0),
                "wounds": int(it.get("wounds") or 0),
            }
    return {"ok": False, "code": "HERO_NOT_FOUND", "detail": hero_id}



