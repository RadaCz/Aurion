from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import hashlib


def _build_retaliation_forecast_or_none(*, world: Dict[str, Any], player_id: str,
                                        repo_root: Path) -> Optional[Dict[str, Any]]:
    """Wrapper that catches every possible error from the forecast builder
    so a malformed config or missing world state never breaks /status."""
    try:
        from game.mvp.retaliation_forecast_v1 import build_retaliation_forecast
        return build_retaliation_forecast(world=world, player_id=player_id, repo_root=repo_root)
    except (OSError, ValueError, TypeError, KeyError, ImportError, AssertionError) as _e:
        print("[OPS_WARN] retaliation_forecast build failed:", str(_e)[:120])
        return None


def _unit_economy_projection() -> Dict[str, Any]:
    """Per-unit train cost (n=1) + flat batch duration from the unit_economy SSOT."""
    from game.mvp.unit_economy import unit_train_cost, unit_train_duration
    out: Dict[str, Any] = {}
    for unit in ("militia", "archer", "scout"):
        out[unit] = {
            "cost": unit_train_cost(unit, amount=1),
            "duration_ticks": int(unit_train_duration(unit, amount=1)),
        }
    return out


def _troop_upkeep_projection(
    troops: Dict[str, Any],
    params: Dict[str, Any],
    *,
    wd: Optional[Path] = None,
    world: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Read-time mirror of BOTH food-upkeep sinks so the UI can show an
    honest NET food rate:

    - P35.1 (KROK 46): militia=1, archer=2, scout=1 food per tick, active
      only when world.params.unit_upkeep_enabled == 1 (legacy default off).
    - economy governor: ceil(total_troops * rate / 10) food per tick, rate
      from economy_state.json upkeep_rates.food_per_10_troops (governor
      default 1) + season ruleset params.upkeep_rate_bonus. This sink runs
      regardless of unit_upkeep_enabled — the projection previously ignored
      it and reported {enabled:false, 0} while the ledger drained food
      every tick (found live: food pinned at 0 under a "+30 ▲" bar)."""
    def _n(key: str) -> int:
        try:
            return max(0, int(troops.get(key, 0) or 0)) if isinstance(troops, dict) else 0
        except (TypeError, ValueError):
            return 0

    p35_enabled = 0
    if isinstance(params, dict):
        try:
            p35_enabled = int(params.get("unit_upkeep_enabled") or 0)
        except (TypeError, ValueError):
            p35_enabled = 0
    per_tick = 0
    if p35_enabled == 1:
        per_tick = _n("militia") * 1 + _n("archer") * 2 + _n("scout") * 1

    # Governor sink mirror (same formula as economy_governor.govern).
    governor_per_tick = 0
    if wd is not None:
        try:
            econ = _read_json_safe(Path(wd) / "economy_state.json", {})
            upkeep = econ.get("upkeep_rates") if isinstance(econ, dict) and isinstance(econ.get("upkeep_rates"), dict) else {}
            rate = int(upkeep.get("food_per_10_troops", 1) or 0)
            season_bonus = 0
            try:
                from game.mvp.rulesets import get_ruleset
                rs = get_ruleset(world if isinstance(world, dict) else {})
                rs_params = rs.get("params") if isinstance(rs, dict) and isinstance(rs.get("params"), dict) else {}
                season_bonus = int(rs_params.get("upkeep_rate_bonus", 0) or 0)
            except (ImportError, TypeError, ValueError, KeyError):
                season_bonus = 0  # ruleset unavailable -> no seasonal bonus
            rate += season_bonus
            total = sum(_n(k) for k in (troops.keys() if isinstance(troops, dict) else []))
            if rate > 0 and total > 0:
                governor_per_tick = (int(total) * int(rate) + 9) // 10
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
            governor_per_tick = 0

    total_per_tick = int(per_tick) + int(governor_per_tick)
    return {"enabled": bool(p35_enabled == 1 or governor_per_tick > 0),
            "food_per_tick": total_per_tick}


def _read_json_safe(p: Path, default: Any) -> Any:
    try:
        if not p.exists():
            return default
        return _read_json(p)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _project_field_slots(village: Dict[str, Any]) -> Dict[str, int]:
    """field_slots_v1 projection (read-only; never mutates truth)."""
    try:
        from game.mvp.field_slots_v1 import project_field_slots
        return project_field_slots(village)
    except (ImportError, TypeError, ValueError, KeyError):
        return {}


def _load_active_expeditions(wd: Path, *, player_id: str, tick: int) -> Dict[str, Any]:
    """Return the player's live expedition projection for the main status read."""
    doc = _read_json_safe(wd / "expeditions.json", {"items": []})
    items = doc.get("items") if isinstance(doc, dict) else []
    if not isinstance(items, list):
        items = []

    active: List[Dict[str, Any]] = []
    live_states = {"SENT", "TRAVELING", "ARRIVED", "IN_PROGRESS", "RESOLVED"}
    for raw in items:
        if not isinstance(raw, dict) or str(raw.get("owner_id") or "") != str(player_id):
            continue
        status = str(raw.get("status") or "")
        if status not in live_states or (status == "RESOLVED" and bool(raw.get("claimed"))):
            continue
        item = dict(raw)
        try:
            arrive_tick = int(item.get("arrive_tick") or 0)
        except (TypeError, ValueError):
            arrive_tick = 0
        item["arrive_tick"] = arrive_tick
        item["eta_ticks"] = max(0, arrive_tick - int(tick)) if status in {"SENT", "TRAVELING"} else 0
        active.append(item)

    active.sort(key=lambda item: (
        int(item.get("arrive_tick") or 0),
        str(item.get("expedition_id") or ""),
    ))
    return {"schema": "active_expeditions_v1", "items": active, "now_tick": int(tick)}


def _load_inventory_doc(wd: Path, *, player_id: str) -> Dict[str, Any]:
    """Return a minimal inventory summary (inventory.json).

    This file is a UI convenience; truth for crafted fungibles lives in items.json.
    """
    invp = wd / "inventory.json"
    doc = _read_json_safe(invp, {"schema": "inventory_v0", "items": [], "equipped": {}})
    items = doc.get("items") if isinstance(doc, dict) else None
    equipped = doc.get("equipped") if isinstance(doc, dict) else None
    if not isinstance(items, list):
        items = []
    if not isinstance(equipped, dict):
        equipped = {}

    # Filter stash to player-owned (or unowned) items only.
    stash: List[Dict[str, Any]] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        owner = str(it.get("owner_id") or "")
        if owner and owner != str(player_id):
            continue
        stash.append({
            "item_id": str(it.get("item_id") or it.get("id") or ""),
            "name": str(it.get("name") or ""),
            "slot": str(it.get("slot") or ""),
            "type": str(it.get("type") or ""),
            "rarity": str(it.get("rarity") or ""),
            "affix": it.get("affix"),
        })

    # Equipped slots are references; resolve shallowly.
    eq_out: Dict[str, Any] = {}
    for slot in ("head", "body", "weapon"):
        iid = equipped.get(slot)
        if not iid:
            continue
        iid_s = str(iid)
        # Try to find in stash.
        found = None
        for it in stash:
            if str(it.get("item_id") or "") == iid_s:
                found = it
                break
        if found is not None:
            eq_out[slot] = {"id": iid_s, "name": str(found.get("name") or "") or iid_s}
        else:
            eq_out[slot] = {"id": iid_s, "name": iid_s}

    return {"schema": str(doc.get("schema") or "inventory_v0"), "equipped": eq_out, "stash": stash}


def _load_items_fungible_summary(wd: Path, *, player_id: str) -> Dict[str, Any]:
    """Return a minimal items.json fungible summary for UI."""
    try:
        from game.mvp.items import ensure_items_doc
        doc = ensure_items_doc(str(wd))
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        doc = {"schema": "items_v1", "players": {}}
    players = doc.get("players") if isinstance(doc, dict) else None
    if not isinstance(players, dict):
        players = {}
    pdata = players.get(str(player_id)) if isinstance(players.get(str(player_id)), dict) else {}
    fungible = pdata.get("fungible") if isinstance(pdata.get("fungible"), dict) else {}

    unitgear: Dict[str, int] = {}
    keys: Dict[str, int] = {}
    salvage: Dict[str, int] = {}
    for k in sorted(fungible.keys(), key=lambda x: str(x)):
        try:
            v = int(fungible.get(k) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            v = 0
        if v <= 0:
            continue
        ks = str(k)
        if ks.startswith("unitgear/"):
            unitgear[ks] = int(v)
        elif ks.startswith("key/"):
            keys[ks] = int(v)
        elif ks.startswith("shard_") or ks.startswith("salvage/"):
            salvage[ks] = int(v)

    # UI-only magic content: battle spells list + deterministic alchemy recipes.
    magic_ui: Dict[str, Any] = {"battle_spells": {}, "alchemy": {"recipes": {}}}
    try:
        repo_root = Path(__file__).resolve().parents[2]
        bs_path = repo_root / "game" / "content" / "battle" / "battle_spells_v1.json"
        if bs_path.exists():
            bs = json.loads(bs_path.read_text(encoding="utf-8"))
            sp = bs.get("spells") if isinstance(bs, dict) else None
            if isinstance(sp, dict):
                # Minimal fields for UI: key -> {phase,cooldown,requires_item}
                bs_out: Dict[str, Any] = {}
                for k in sorted(sp.keys(), key=lambda x: str(x)):
                    cfg = sp.get(k)
                    if not isinstance(cfg, dict):
                        continue
                    gate = cfg.get("gate") if isinstance(cfg.get("gate"), dict) else {}
                    req_item = str(gate.get("requires_item") or "").strip()
                    bs_out[str(k)] = {
                        "phase": str(cfg.get("phase") or ""),
                        "cooldown_ticks": int(cfg.get("cooldown_ticks") or 0),
                        "requires_item": req_item,
                    }
                magic_ui["battle_spells"] = bs_out

        al_path = repo_root / "game" / "content" / "magic" / "alchemy_v1.json"
        if al_path.exists():
            al = json.loads(al_path.read_text(encoding="utf-8"))
            rc = al.get("recipes") if isinstance(al, dict) else None
            if isinstance(rc, dict):
                rc_out: Dict[str, Any] = {}
                for rk in sorted(rc.keys(), key=lambda x: str(x)):
                    spec = rc.get(rk)
                    if not isinstance(spec, dict):
                        continue
                    inputs = spec.get("inputs") if isinstance(spec.get("inputs"), dict) else {}
                    inp_out = {str(k): int(inputs.get(k) or 0) for k in sorted(inputs.keys(), key=lambda x: str(x))}
                    rc_out[str(rk)] = {
                        "inputs": inp_out,
                        "out_scroll": str(spec.get("out_scroll") or ""),
                        "learn_spell": str(spec.get("learn_spell") or ""),
                    }
                magic_ui["alchemy"] = {"recipes": rc_out}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        magic_ui = {"battle_spells": {}, "alchemy": {"recipes": {}}}

    # KROK 176: Weekly chest status (config-gated)
    weekly_quest = {"enabled": False}
    try:
        from game.mvp.weekly_rewards_v1 import compute_weekly_quest_status
        weekly_quest = compute_weekly_quest_status(str(wd), player_id=str(player_id))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError, ImportError):
        weekly_quest = {"enabled": False}

    return {
        "schema": str(doc.get("schema") or "items_v1"),
        "unitgear": unitgear,
        "keys": keys,
        "salvage": salvage,
    }


def _read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _stable_mod(text: str, mod: int) -> int:
    if mod <= 0:
        raise ValueError("mod must be positive")
    h = hashlib.sha256(text.encode("utf-8")).digest()
    n = int.from_bytes(h[:8], "big", signed=False)
    return n % mod


def _get_villager_pool(wd: Path, village_id: str) -> Dict[str, Any]:
    # Never throw from status path; status must be resilient.
    try:
        from game.mvp.villager_pool import get_villager_pool
        return get_villager_pool(str(wd), village_id)
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"total": 0, "alive": 0, "wounded": 0, "last_regen_tick": 0}


def _as_int_map(d: Any) -> Dict[str, int]:
    out: Dict[str, int] = {}
    if isinstance(d, dict):
        for k in sorted(d.keys()):
            try:
                out[str(k)] = int(d.get(k) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                out[str(k)] = 0
    return out


def _calculate_building_effects(
    v: Dict[str, Any],
    params: Dict[str, Any],
    *,
    world_seed: int,
    player_doc: Optional[Dict[str, Any]] = None,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """KROK 45: Calculate building effects for UI display.

    Determinism contract:
    - Read-only: derived only from provided inputs and deterministic tile generation.
    - No mutation of inputs (except local copies).
    - If tile snapshot exists on village (v.tile_resources), prefer it.

    estimated_base_production_per_tick: when the caller provides the richer
    context (player_doc/world/world_config), the estimate comes from the
    REAL production engine (compute_village_production_snapshot — the same
    SSOT the tick applies), so the resource bar shows rates the player
    actually receives (villagers allocation, faction bonuses, world
    multiplier included). The legacy naive formula (tile × building-mult ×
    rate) remains only as a fallback — found live showing 4-6x inflated
    rates and a "full in Nt" ETA that never happens.
    """
    buildings = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
    effects = {}
    
    # Warehouse: increases resource cap. SSOT is the production snapshot
    # (production_engine._resource_cap = 1200 + 250/warehouse) — the same number the upgrade
    # preview and the tick storage clamp use. This HUD value used to be 1500 + 200/warehouse,
    # so the warehouse upgrade preview advertised +250 while the HUD cap and the stored cap
    # moved +200 (the +250/+200 lie). One formula now.
    warehouse_lvl = int(buildings.get("warehouse", 0) or 0)
    effects["resource_cap"] = 1200 + (warehouse_lvl * 250)
    effects["warehouse_bonus"] = warehouse_lvl * 250

    # Granary: raises the FOOD cap only, +500/level (mirrors tick_runner's
    # real enforcement in _village_food_cap; decoupled from buildings_d_enabled).
    granary_lvl = int(buildings.get("granary", 0) or 0)
    effects["food_cap"] = effects["resource_cap"] + (granary_lvl * 500)
    effects["granary_bonus"] = granary_lvl * 500

    # Barracks: training speed multiplier (MVP: 1.0 + 0.1 per level)
    barracks_lvl = int(buildings.get("barracks", 0) or 0)
    effects["train_speed_mult"] = 1.0 + (barracks_lvl * 0.1)
    effects["barracks_level"] = barracks_lvl
    
    # Wall: defense bonus (already used in battle, just display)
    wall_lvl = int(buildings.get("wall", 0) or 0)
    effects["defense_bonus"] = wall_lvl * 2
    effects["wall_level"] = wall_lvl
    
    # Farm: production (crop_field ring slot aliases to farm in quest copy)
    try:
        from game.mvp.quests_v1 import building_level as _bld_level
        farm_lvl = int(_bld_level(buildings, "farm"))
    except (ImportError, TypeError, ValueError):
        farm_lvl = int(buildings.get("farm", 0) or 0)
    effects["farm_level"] = farm_lvl

    # Fields (Travian feel): estimate base per-tick production from tile snapshot and field buildings.
    # This is intentionally an *estimate* for UI projection (e.g., "after build completes").
    # SSOT production remains v.production written by the tick runner.
    try:
        from game.world.map_generator import get_tile
    except (ImportError, OSError, ValueError, TypeError):
        get_tile = None  # type: ignore

    rate = int(params.get("resource_rate_per_tick", 5) or 5)
    try:
        x = int(v.get("x") or 0)
        y = int(v.get("y") or 0)
    except (TypeError, ValueError):
        x, y = 0, 0

    base = v.get("tile_resources") if isinstance(v.get("tile_resources"), dict) else {}
    if not base and get_tile is not None:
        tile = get_tile(int(x), int(y), str(int(world_seed)))
        tr = (tile.get("resources") or {}) if isinstance(tile, dict) else {}
        base = {
            "wood": int(tr.get("wood", 0) or 0),
            "clay": int(tr.get("clay", 0) or 0),
            "iron": int(tr.get("iron", 0) or 0),
            "food": int(tr.get("crop", 0) or 0),
        }

    lumber_lvl = int(buildings.get("lumberyard", 0) or 0)
    clay_lvl = int(buildings.get("clay_pit", 0) or 0)
    iron_lvl = int(buildings.get("iron_mine", 0) or 0)
    crop_lvl = int(buildings.get("crop_field", 0) or 0)

    def _mul_floor(n: int, mult_milli: int) -> int:
        # n * mult_milli / 1000 floor, deterministic integer.
        return int(max(0, (int(n) * int(mult_milli)) // 1000))

    wood_m = 1000 + (lumber_lvl * 100)
    clay_m = 1000 + (clay_lvl * 100)
    iron_m = 1000 + (iron_lvl * 100)
    food_m = 1000 + (crop_lvl * 100)

    est = {
        "wood": _mul_floor(int(base.get("wood", 0) or 0), int(wood_m)) * int(rate),
        "clay": _mul_floor(int(base.get("clay", 0) or 0), int(clay_m)) * int(rate),
        "iron": _mul_floor(int(base.get("iron", 0) or 0), int(iron_m)) * int(rate),
        "food": _mul_floor(int(base.get("food", 0) or 0), int(food_m)) * int(rate),
    }

    # Production SSOT: with full context, replace the naive estimate with the
    # engine's own snapshot — the exact per-tick the tick runner applies.
    if player_doc is not None and get_tile is not None:
        snap_est = None
        try:
            from game.mvp.production_engine import (
                _load_factions_doc,
                compute_village_production_snapshot,
            )
            try:
                prod_mult = float((world or {}).get("production_multiplier") or 1.0)
            except (TypeError, ValueError):
                prod_mult = 1.0
            snap = compute_village_production_snapshot(
                v,
                player_doc if isinstance(player_doc, dict) else {},
                world={"seed": int(world_seed), "production_multiplier": prod_mult, "params": params},
                world_config=world_config if isinstance(world_config, dict) else {},
                get_tile=lambda xx, yy: get_tile(int(xx), int(yy), str(int(world_seed))),
                factions_doc=_load_factions_doc(),
                ruleset_params=params,
                storage_bonus=float(v.get("storage_bonus") or 0.0),
            )
            pt = snap.get("per_tick") if isinstance(snap, dict) else None
            if isinstance(pt, dict):
                snap_est = {k: int(pt.get(k, 0) or 0) for k in ("wood", "clay", "iron", "food")}
        except (ImportError, OSError, ValueError, TypeError, KeyError):
            snap_est = None  # keep the naive fallback rather than fail the whole status
        if snap_est is not None:
            est = snap_est

    effects["estimated_base_production_per_tick"] = est

    return effects


def _building_projections(v, player_doc, world, world_config, params, get_tile):
    try:
        from game.mvp.building_projection_v1 import compute_building_projections
        return compute_building_projections(
            v, player_doc, world=world, world_config=world_config,
            ruleset_params=params, get_tile=get_tile,
        )
    except (ImportError, OSError, ValueError, TypeError, KeyError):
        return {}


def _tail_jsonl(p: Path, n: int) -> List[dict]:
    if n <= 0 or not p.exists():
        return []
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return []
    out: List[dict] = []
    for ln in lines[-n:]:
        ln = (ln or "").strip()
        if not ln:
            continue
        try:
            o = json.loads(ln)
            if isinstance(o, dict):
                out.append(o)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("STATUS_CLI_EVENT_PARSE_FAILED") from e
    return out


def _load_inventory_for_player(wd: Path, *, player_id: str) -> Dict[str, Any]:
    """Load inventory.json (stash + equipped) for UI.

    This is a UI-facing summary; gameplay SSOT for many items lives in items.json and heroes.json.
    Status must be resilient.
    """
    # D2: single server-derived projection (per-player equipped authority,
    # damage_bonus_pct / equipped / can_salvage flags) — see
    # game/gear/hero_gear_projection_v1.py.
    try:
        from game.gear.hero_gear_projection_v1 import inventory_projection
        repo_root = Path(__file__).resolve().parents[2]
        return inventory_projection(workdir=str(wd), player_id=str(player_id),
                                    repo_root=repo_root)
    except (OSError, ValueError, TypeError, KeyError, ImportError):
        return {"schema": "inventory_v0", "equipped": {}, "stash": []}


def _load_items_fungible_for_player(wd: Path, *, player_id: str) -> Dict[str, int]:
    """Load items.json fungible counts for player (unitgear, keys, salvage mats, etc.)."""
    try:
        from game.mvp.items import ensure_items_doc
        items_doc = ensure_items_doc(str(wd))
        players = items_doc.get("players") if isinstance(items_doc, dict) else None
        if not isinstance(players, dict):
            return {}
        p = players.get(str(player_id))
        if not isinstance(p, dict):
            return {}
        fungible = p.get("fungible")
        if not isinstance(fungible, dict):
            return {}
        out: Dict[str, int] = {}
        for k in sorted(fungible.keys(), key=lambda x: str(x)):
            try:
                out[str(k)] = int(fungible.get(k) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                out[str(k)] = 0
        return out
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}


def _load_salvage_shards_for_player(wd: Path, *, player_id: str) -> Dict[str, int]:
    """Read hero shards (salvage) from heroes.json."""
    hp = wd / "heroes.json"
    doc = _read_json_safe(hp, {})
    if not isinstance(doc, dict):
        return {}
    items = doc.get("items")
    if not isinstance(items, list):
        return {}
    hero = None
    for it in items:
        if not isinstance(it, dict):
            continue
        if str(it.get("owner_id") or "") != str(player_id):
            continue
        hero = it
        break
    if not isinstance(hero, dict):
        return {}
    shards = hero.get("shards")
    if not isinstance(shards, dict):
        return {}
    out: Dict[str, int] = {}
    for k in sorted(shards.keys(), key=lambda x: str(x)):
        try:
            out[str(k)] = int(shards.get(k) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            out[str(k)] = 0
    return out


def _load_hero_for_player(wd: Path, *, player_id: str, tick: int) -> Dict[str, Any]:
    """Return a minimal hero summary for UI.

    heroes.json is SSOT for hero state.
    Status must be resilient and must not throw.
    """
    hp = wd / "heroes.json"
    if not hp.exists():
        hid0 = f"hero_{player_id}"
        return {"id": hid0, "hero_id": hid0, "owner_id": player_id, "level": 0, "xp": 0,
                "awakened": False, "registered": False, "fatigue": 0, "spell_cooldowns": {}}
    try:
        doc = _read_json(hp)
        items = doc.get("items") if isinstance(doc, dict) else None
        if not isinstance(items, list):
            hid0 = f"hero_{player_id}"
            return {"id": hid0, "hero_id": hid0, "owner_id": player_id, "level": 0, "fatigue": 0,
                    "awakened": False, "registered": False, "spell_cooldowns": {}}
        hero: Dict[str, Any] | None = None
        for it in items:
            if not isinstance(it, dict):
                continue
            if str(it.get("owner_id") or "") != str(player_id):
                continue
            hero = it
            break
        if hero is None:
            hid0 = f"hero_{player_id}"
            return {"id": hid0, "hero_id": hid0, "owner_id": player_id, "level": 0, "fatigue": 0,
                    "awakened": False, "registered": False, "spell_cooldowns": {}}

        hid = str(hero.get("hero_id") or f"hero_{player_id}")
        lvl = int(hero.get("level") or 0)
        fat = int(hero.get("fatigue") or 0)
        hcls = str(hero.get("class") or "")
        stats = hero.get("stats") if isinstance(hero.get("stats"), dict) else {}
        st_str = int(stats.get("str") or 0)
        st_dex = int(stats.get("dex") or 0)
        st_int = int(stats.get("int") or 0)
        # Deterministic, UI-only derived measure.
        combat_power = int(lvl) * 10 + (st_str * 2) + (st_dex * 2) + (st_int * 2)

        cds = hero.get("spell_cooldowns")
        if not isinstance(cds, dict):
            cds = {}
        remaining: Dict[str, int] = {}
        for k in sorted(cds.keys(), key=lambda x: str(x)):
            try:
                until = int(cds.get(k) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                until = 0
            rem = int(until) - int(tick)
            remaining[str(k)] = rem if rem > 0 else 0

        # Optional hero spellbook (learned via alchemy) + minimal inventory summary for UI gating.
        sb = hero.get("spellbook")
        if not isinstance(sb, list):
            sb = []
        sb_out = sorted([str(x) for x in sb if str(x).strip()])

        inv = hero.get("inventory")
        inv_counts: Dict[str, int] = {}
        if isinstance(inv, list):
            for e in inv:
                if not isinstance(e, dict):
                    continue
                et = str(e.get("type") or "")
                ek = str(e.get("key") or "")
                if not et or not ek:
                    continue
                try:
                    q = int(e.get("qty") or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    q = 0
                if q <= 0:
                    continue
                k = f"{et}:{ek}"
                inv_counts[k] = int(inv_counts.get(k, 0)) + int(q)

        # 2026-07-13 D2 close (CEO delegation): surface the hero's combat-scope
        # modifiers so the Army panel can show a visible "gear makes gear
        # matter in battle" chip. Values are per-mod deltas in milli (0 = no
        # bonus). Same aggregation battle_v1._hero_combat_modifiers uses at
        # resolve time — this is the client's read-only mirror.
        combat_mods_raw = hero.get("modifiers_milli") if isinstance(hero.get("modifiers_milli"), dict) else {}
        combat_modifiers = {}
        for _ck in ("hp_mult_milli", "damage_mult_milli", "losses_mult_milli", "loot_mult_milli"):
            try:
                combat_modifiers[_ck] = int(combat_mods_raw.get(_ck, 0) or 0)
            except (TypeError, ValueError):
                combat_modifiers[_ck] = 0

        # Phase C2: perks summary — the 19-perk system in game/content/heroes/
        # perks_v1.json was fully backend (HERO_BUY_PERK writes ranks + points
        # here) with no UI at all. Surface owned/ranks/points so the Army perks
        # panel can render a read-only view without a second server round-trip.
        try:
            _perks_owned_raw = hero.get("perks_owned") if isinstance(hero.get("perks_owned"), list) else []
            perks_owned = sorted({str(p) for p in _perks_owned_raw if str(p or "").strip()})
        except (TypeError, ValueError):
            perks_owned = []
        try:
            _perk_ranks_raw = hero.get("perk_ranks") if isinstance(hero.get("perk_ranks"), dict) else {}
            perk_ranks = {str(k): int(v) for k, v in sorted(_perk_ranks_raw.items()) if str(k).strip()}
        except (TypeError, ValueError):
            perk_ranks = {}
        try:
            _pp_spent = int(hero.get("perk_points_spent") or 0)
        except (TypeError, ValueError):
            _pp_spent = 0
        try:
            _pp_earned = int(hero.get("perk_points_earned") or 0)
        except (TypeError, ValueError):
            _pp_earned = 0
        # Perk points total mirrors the spend rule in tick_runner.py:3435 —
        # max(0, level-1, earned). Level 1 → 0 points; each level up = +1.
        _lvl_i = max(0, int(lvl))
        perk_points_total = max(0, _lvl_i - 1, _pp_earned)
        perk_points_available = max(0, perk_points_total - _pp_spent)

        return {
            "id": hid,
            "hero_id": hid,
            "owner_id": str(player_id),
            "class": hcls,
            "level": int(lvl),
            "xp": int(hero.get("xp") or 0),
            "registered": True,
            "awakened": int(lvl) >= 1 and bool(hcls),
            "atk": int(st_str * 2 + lvl),
            "hp": int(50 + lvl * 10 + st_str * 3),
            "hp_max": int(50 + lvl * 10 + st_str * 3),
            "fatigue": int(fat),
            "combat_power": int(combat_power),
            "combat_modifiers": combat_modifiers,
            "spell_cooldowns": {str(k): int(cds.get(k) or 0) for k in sorted(cds.keys(), key=lambda x: str(x))},
            "spell_cooldowns_remaining": remaining,
            "spellbook": sb_out,
            "inventory_counts": {str(k): int(inv_counts.get(k) or 0) for k in sorted(inv_counts.keys(), key=lambda x: str(x))},
            "perks_owned": perks_owned,
            "perk_ranks": perk_ranks,
            "perk_points_total": int(perk_points_total),
            "perk_points_spent": int(_pp_spent),
            "perk_points_available": int(perk_points_available),
        }
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        hid = f"hero_{player_id}"
        return {"id": hid, "hero_id": hid, "owner_id": player_id, "level": 0, "fatigue": 0,
                "awakened": False, "registered": False, "spell_cooldowns": {}}


def _progression_summary(wd: Path, *, player_id: str, hero_summary: Any) -> Dict[str, Any]:
    """Phase C3 progression-arc chips: what tier ladder is the player on?

    Reads `dungeon_runs.json` (the run-state SSOT) filtered by
    `player_id`. World.stats.dungeon_wins_by_tier is WORLD-scoped and
    aggregates every player's clears — it would answer the wrong
    question here (the C4 review caught this). NaN/Inf-safe: every
    coercion is wrapped, so a corrupt counter can't 500 /api/game/status.
    """
    tiers_cleared: Dict[str, int] = {}
    highest_tier_cleared = 0
    try:
        runs_path = wd / "dungeon_runs.json"
        if runs_path.exists():
            runs_doc = _read_json_safe(runs_path, {}) or {}
            runs = runs_doc.get("runs") if isinstance(runs_doc, dict) else {}
            if isinstance(runs, dict):
                for _rid, run in sorted(runs.items(), key=lambda kv: str(kv[0])):
                    if not isinstance(run, dict):
                        continue
                    if str(run.get("player_id") or "") != str(player_id):
                        continue
                    if str(run.get("status") or "") != "CLEARED":
                        continue
                    try:
                        run_tier = int(run.get("dungeon_tier") or 0)
                    except (ValueError, TypeError):
                        run_tier = 0
                    if run_tier <= 0:
                        continue
                    key = str(run_tier)
                    tiers_cleared[key] = int(tiers_cleared.get(key, 0)) + 1
                    if run_tier > highest_tier_cleared:
                        highest_tier_cleared = run_tier
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        # Fail-open: an empty progression block is better than a 500 —
        # the chip just shows "0/3" and the player keeps playing.
        tiers_cleared = {}
        highest_tier_cleared = 0
    # Hero XP to next: level = 1 + xp//100 (spend rule elsewhere in engine).
    hero = hero_summary if isinstance(hero_summary, dict) else {}
    try:
        xp = int(hero.get("xp") or 0)
    except (ValueError, TypeError):
        xp = 0
    xp_in_level = max(0, xp) % 100 if xp >= 0 else 0
    xp_to_next = max(0, 100 - xp_in_level)
    return {
        "dungeon_tier_max": 3,
        "highest_dungeon_tier_cleared": int(highest_tier_cleared),
        "dungeon_wins_by_tier": tiers_cleared,
        "hero_xp": int(max(0, xp)),
        "hero_xp_in_level": int(xp_in_level),
        "hero_xp_to_next": int(xp_to_next),
    }


def _load_research_surface(wd: Path, v: Any, *, player_id: str,
                           tick: int) -> Tuple[Dict[str, Any], bool, List[dict]]:
    """Research tree for one village — for BOTH player_flow and the status body.

    Returns (surface, active, queue): the status body publishes the latter two,
    so they must come from the same derivation the surface was built from.

    Depends only on the village doc, workdir, player and tick. It used to be
    computed far BELOW the player_flow call, so the guided research action read a
    key the flow was never handed and sat dead in production while its unit test
    (on a synthesised status) stayed green. One helper, one call site, so the two
    surfaces cannot disagree. NOTE: dungeon_keys/gear_by_role used to sit between
    these two halves — unrelated neighbours, not dependencies.
    """
    _vrs = v.get("research") if isinstance(v, dict) else {}
    research_active = False
    research_queue: List[dict] = []
    if isinstance(_vrs, dict) and str(_vrs.get("schema") or "") == "research_state_v1":
        research_active = bool(_vrs.get("active"))
        if research_active:
            rk = str(_vrs.get("research_key") or "")
            research_queue = [{
                "research_key": rk,
                "finish_tick": int(_vrs.get("finish_tick") or 0),
                "label_key": f"research.{rk}" if rk else "",
                "title": rk,
            }]
    if not research_active:
        # CONTRACT art.8 (audit 2026-07-16 finding: "Start research returns
        # 200/queued but the tree never shows progress"): the UI's
        # doResearchStart sends payload {tech_id} with no village_id, which
        # routes RESEARCH_START to the LEGACY player-scoped store
        # (game/alpha/research.py research.json) — while this surface read
        # ONLY the village-scoped research_state_v1. Write and read were two
        # different stores, so an active research was invisible forever
        # (same defect class as the dungeon report projection). Project the
        # legacy active record here so the tree tells the truth.
        try:
            from game.alpha.research import get_research_state
            _lst = get_research_state(str(wd), player_id)
            _lact = _lst.get("active") if isinstance(_lst, dict) else None
            if isinstance(_lact, dict) and str(_lact.get("tech_id") or "").strip():
                research_active = True
                _lrk = str(_lact.get("tech_id")).strip()
                research_queue = [{
                    "research_key": _lrk,
                    "finish_tick": int(_lact.get("end_tick") or 0),
                    "label_key": f"research.{_lrk}",
                    "title": _lrk,
                }]
        except (OSError, ValueError, TypeError, KeyError, ImportError,
                json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            research_active = False

    _research_done = v.get("research_done") if isinstance(v, dict) else []
    if not isinstance(_research_done, list):
        _research_done = []
    research_surface: dict = {}
    try:
        from game.mvp.research_surface_v1 import build_research_surface
        _blds_rs = _as_int_map(v.get("buildings") if isinstance(v, dict) else {})
        research_surface = build_research_surface(
            village_buildings=_blds_rs,
            research_done=_research_done,
            research_active=research_active,
            research_queue=research_queue,
            tick=int(tick),
        )
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        research_surface = {}
    return research_surface, bool(research_active), list(research_queue)


def _threat_summary_block(world: dict, player_id: str, travels: List[dict], village_food: int = 0) -> dict:
    """Project the player's threat into the status envelope. Reads the incoming retaliation (if any)
    from the travels the caller already built — the retaliation projection is a travel with
    mission=="retaliation" — so no second events.jsonl scan and all threat surfaces stay in agreement.

    `can_patrol` is the guided-CTA gate: the strike is not just cancellable in time (can_cancel) but the
    player can actually AFFORD the PATROL (food >= PATROL_FOOD_COST). Offering PATROL on can_cancel alone
    would be a dead click when food < the cost — the command rejects (patrol_not_enough_food) and the
    strike still lands. Food is the ONLY acceptance gate (defense_rules_v1.patrol_disabled_reason)."""
    try:
        from game.mvp.threat_retaliation_v1 import threat_summary as _threat_summary
        _retal = next((tv for tv in (travels or [])
                       if isinstance(tv, dict) and str(tv.get("mission") or "") == "retaliation"), None)
        eta = int(_retal.get("eta_ticks") or 0) if isinstance(_retal, dict) else None
        _can_cancel = bool(_retal.get("can_cancel")) if isinstance(_retal, dict) else False
        _deadline = (int(_retal.get("cancel_deadline_tick"))
                     if isinstance(_retal, dict) and _retal.get("cancel_deadline_tick") is not None else None)
        block = _threat_summary(world if isinstance(world, dict) else {}, str(player_id),
                                incoming=bool(_retal), eta_ticks=eta,
                                can_cancel=_can_cancel, cancel_deadline_tick=_deadline)
        can_patrol = bool(_can_cancel)
        if can_patrol:
            try:
                from game.mvp.defense_rules_v1 import patrol_rules
                can_patrol = int(village_food or 0) >= int((patrol_rules() or {}).get("food_cost") or 0)
            except (ImportError, OSError, ValueError, TypeError, KeyError):
                can_patrol = False
        block["can_patrol"] = bool(can_patrol)
        return block
    except (ImportError, OSError, ValueError, TypeError, KeyError):
        return {"value": 0, "value_100": 0, "level": "CALM",
                "thresholds": {"wary": 60, "danger": 120}, "incoming": False, "eta_ticks": None,
                "can_cancel": False, "cancel_deadline_tick": None, "can_patrol": False}


def read_status_summary(workdir: str, player_id: str, active_village_id: str | None = None) -> dict:
    """Return a stable UI-oriented status envelope (SSOT for MiniApp cockpit).

    active_village_id (Multi-Village Phase 1, 2026-07-13): selects which of
    the player's owned villages the single `village`/`village_id` fields (and
    everything derived from them) describe. Must be one of the player's own
    village ids -- an unset or invalid selector falls back to the previous
    default-first behavior, so a single-village player's output is unchanged.
    """
    from game.mvp.reports_cli import list_reports_for_player, read_report
    from game.mvp.map_guidance import compute_map_guidance_v1

    wd = Path(workdir)
    # Ops/config (never truth): Vertical Slice / UI gates.
    vs_cfg: dict = {"enabled": False, "profile": "", "ui_hide": {}}
    # World config (never truth): Travian-like villagers/worker system knobs.
    villagers_cfg: dict = {"enabled": False}
    try:
        wc_path = wd / "world_config.json"
        if wc_path.exists():
            wc = json.loads(wc_path.read_text(encoding="utf-8"))
            if isinstance(wc, dict):
                vs = wc.get("vertical_slice")
                if isinstance(vs, dict):
                    ui_hide = vs.get("ui_hide") if isinstance(vs.get("ui_hide"), dict) else {}
                    vs_cfg = {
                        "enabled": bool(vs.get("enabled", False)),
                        "profile": str(vs.get("profile") or ""),
                        "ui_hide": {str(k): bool(v) for k, v in sorted(ui_hide.items())},
                    }
                vcfg = wc.get("villagers")
                if isinstance(vcfg, dict):
                    # Keep only stable, UI-relevant knobs.
                    villagers_cfg = {
                        "enabled": bool(vcfg.get("enabled")),
                        "growth_per_farm_level_milli": int(vcfg.get("growth_per_farm_level_milli") or 0),
                        "max_villagers_per_village": int(vcfg.get("max_villagers_per_village") or 0),
                        "default_alloc_milli": {
                            str(k): int(v)
                            for k, v in sorted((vcfg.get("default_alloc_milli") or {}).items(), key=lambda kv: str(kv[0]))
                            if str(k) in ("wood", "clay", "iron", "food")
                        },
                    }
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("STATUS_CLI_SUMMARY_FAILED") from e
    world = _read_json(wd / "world.json") if (wd / "world.json").exists() else {}
    villages_doc = _read_json(wd / "villages.json") if (wd / "villages.json").exists() else {}
    vs = (villages_doc.get("villages") or {}) if isinstance(villages_doc, dict) else {}

    # Player doc (truth): needed for map guidance (seen/scanned tiles, quest target, position).
    players_doc = _read_json(wd / "players.json") if (wd / "players.json").exists() else {}
    players = (players_doc.get("players") or {}) if isinstance(players_doc, dict) else {}
    player_doc = players.get(str(player_id)) if isinstance(players, dict) else None
    if not isinstance(player_doc, dict):
        player_doc = {"id": str(player_id)}

    # Full world config for the production-SSOT estimate (read-only).
    try:
        from game.mvp.world_config import load_world_config as _lwc_full
        _world_cfg_full: Dict[str, Any] = _lwc_full(str(wd))
        if not isinstance(_world_cfg_full, dict):
            _world_cfg_full = {}
    except (ImportError, OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        _world_cfg_full = {}

    tick = int(world.get("tick", 0) or 0)
    seed_raw = world.get("seed", 1)
    if isinstance(seed_raw, int):
        seed = int(seed_raw)
    else:
        seed = int(_stable_mod(str(seed_raw), 2_000_000_000)) + 1
    frozen = bool(world.get("frozen", False))
    proof = world.get("proof_hash") or world.get("last_proof_hash") or world.get("proof") or ""
    params = (world.get("params") or {}) if isinstance(world.get("params"), dict) else {}

    # Map tile generator for guidance (pure deterministic).
    from game.world.map_generator import get_tile as _get_tile
    from game.world.map_poi_resolver_v1 import PoiResolverContext

    _poi_ctx = PoiResolverContext.from_world(world)

    def _tile_for_guidance(x: int, y: int) -> Dict[str, Any]:
        return _get_tile(int(x), int(y), str(int(seed)), poi_context=_poi_ctx)

    # Deterministic map guidance (no leaks: only scanned POIs are considered).
    map_guidance: Dict[str, Any] = {"schema": "map_guidance_v1", "recommended_target": None}
    try:
        map_guidance = compute_map_guidance_v1(
            workdir=str(wd),
            player_id=str(player_id),
            player_doc=dict(player_doc),
            world_seed=str(int(seed)),
            get_tile=_tile_for_guidance,
            bounds=50,
        )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        map_guidance = {"schema": "map_guidance_v1", "recommended_target": None}

    # pick player's active village deterministically -- default first owned
    # (unchanged legacy behavior), or the requested selector if it's actually
    # one of the player's own villages (Multi-Village Phase 1, 2026-07-13).
    owned_ids = sorted([vid for vid, v in vs.items() if isinstance(v, dict) and v.get("owner_id") == player_id])
    if active_village_id and active_village_id in owned_ids:
        village_id = active_village_id
    else:
        village_id = owned_ids[0] if owned_ids else ""
    v = vs.get(village_id) if village_id else {}

    # Lightweight summary of every owned village, for a village switcher UI.
    owned_villages_summary: List[dict] = []
    for _oid in owned_ids:
        _ov = vs.get(_oid)
        if not isinstance(_ov, dict):
            continue
        owned_villages_summary.append({
            "id": _oid,
            "name": str(_ov.get("name") or ""),
            "x": int(_ov.get("x") or 0),
            "y": int(_ov.get("y") or 0),
            "hq_level": int((_ov.get("buildings") or {}).get("hq") or 0),
            "active": _oid == village_id,
        })

    resources = _as_int_map(v.get("resources") if isinstance(v, dict) else {})
    caps = _as_int_map(v.get("caps") if isinstance(v, dict) else {})
    production = _as_int_map(v.get("production") if isinstance(v, dict) else {})

    # Villagers state (truth), if present on the village.
    vill_state = v.get("villagers") if isinstance(v, dict) else None
    vill_small = None
    if isinstance(vill_state, dict):
        am = vill_state.get("alloc_milli") if isinstance(vill_state.get("alloc_milli"), dict) else {}
        vill_small = {
            "schema": str(vill_state.get("schema") or "villagers_v1"),
            "total": int(vill_state.get("total") or 0),
            "progress_milli": int(vill_state.get("progress_milli") or 0),
            "alloc_milli": {
                "wood": int(am.get("wood") or 0),
                "clay": int(am.get("clay") or 0),
                "iron": int(am.get("iron") or 0),
                "food": int(am.get("food") or 0),
            },
        }

    # queues (normalize to stable shape)
    def _norm_build(q: Any) -> List[dict]:
        out: List[dict] = []
        if isinstance(q, list):
            for it in q:
                if not isinstance(it, dict):
                    continue
                st = int(it.get("started_tick", it.get("start_tick", tick)) or 0)
                rt = int(it.get("ready_tick", it.get("finish_tick", it.get("done_tick", st))) or 0)
                if rt <= 0 and int(it.get("duration_ticks") or 0) > 0:
                    rt = int(st) + int(it.get("duration_ticks") or 0)
                building = it.get("building") or it.get("name") or it.get("type")
                level_to = int(it.get("level_to") or it.get("to_level") or it.get("level", 0) or 0)
                
                # KROK 49: Calculate projected building effects after completion
                projected_effects = {}
                if building and level_to > 0:
                    # Create a temporary village dict with the projected building level
                    temp_buildings = dict(v.get("buildings", {}) if isinstance(v, dict) else {})
                    temp_buildings[building] = level_to
                    temp_v = dict(v) if isinstance(v, dict) else {}
                    temp_v["buildings"] = temp_buildings
                    projected_effects = _calculate_building_effects(temp_v, params, world_seed=int(seed), player_doc=player_doc, world=world, world_config=_world_cfg_full)
                
                out.append({
                    "type": "BUILD",
                    "building": building,
                    "level": level_to,
                    "level_from": int(it.get("level_from", 0) or 0),
                    "started_tick": st,
                    "ready_tick": rt,
                    "projected_effects": projected_effects,  # KROK 49: Effects after completion
                })
        return out

    def _norm_train(q: Any) -> List[dict]:
        out: List[dict] = []
        if isinstance(q, list):
            for it in q:
                if not isinstance(it, dict):
                    continue
                st = int(it.get("started_tick", it.get("start_tick", tick)) or 0)
                rt = int(it.get("ready_tick", it.get("complete_tick", it.get("done_tick", st))) or 0)
                out.append({
                    "type": "TRAIN",
                    "unit": it.get("unit") or "militia",
                    "count": int(it.get("count", it.get("amount", 0)) or 0),
                    "started_tick": st,
                    "ready_tick": rt,
                })
        return out

    build_items = []
    if isinstance(v, dict):
        ba = v.get("build_active")
        if isinstance(ba, dict) and ba.get("active") is True:
            bkey = str(ba.get("building") or "")
            to_lvl = int(ba.get("level_to") or ba.get("to_level") or 0)
            cur_lvl = int((v.get("buildings") or {}).get(bkey) or 0)
            started_tick = int(ba.get("start_tick") or tick)
            ready_tick = int(ba.get("finish_tick") or 0)
            v_for_effects = dict(v)
            bmap = dict(v.get("buildings") or {})
            bmap[bkey] = to_lvl
            v_for_effects["buildings"] = bmap
            build_items.append({
                "type": "BUILD",
                "building": bkey,
                "level": to_lvl,
                "level_from": cur_lvl,
                "started_tick": started_tick,
                "ready_tick": ready_tick,
                "projected_effects": _calculate_building_effects(v_for_effects, params, world_seed=int(seed), player_doc=player_doc, world=world, world_config=_world_cfg_full),
            })
        build_items.extend(_norm_build(v.get("build_queue") if isinstance(v, dict) else []))

    queues = {
        "build": build_items,
        "train": _norm_train(v.get("train_queue") if isinstance(v, dict) else []),
    }

    troops = _as_int_map(v.get("troops") if isinstance(v, dict) else {})

    # === Map-facing "live objects" (READ-ONLY, derived from truth) ===
    # Goal: enable immersive map rendering (marches, sieges) without relying on logs.
    def _read_jsonl(path: Path) -> List[dict]:
        if not path.exists():
            return []
        out: List[dict] = []
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError, ValueError):
            return []
        for ln in lines:
            s = str(ln or "").strip()
            if not s:
                continue
            try:
                j = json.loads(s)
            except (ValueError, TypeError, json.JSONDecodeError) as e:
                # No silent swallow: corrupted jsonl must surface deterministically.
                raise AssertionError("STATUS_CLI_JSONL_PARSE_FAILED") from e
            if isinstance(j, dict):
                out.append(j)
        return out

    def _vxy(vid_any: Any) -> Optional[Tuple[int, int]]:
        vid = str(vid_any or "").strip()
        if not vid:
            return None
        vv = vs.get(vid)
        if not isinstance(vv, dict):
            return None
        try:
            return (int(vv.get("x") or 0), int(vv.get("y") or 0))
        except (TypeError, ValueError):
            return None

    # Map "march" events (battle/raid/scout/expedition). Deterministic, bounded.
    # Includes:
    #  - outbound: upcoming resolve events (execute_tick > now)
    #  - return: derived view (after resolve, before estimated return complete)
    travels: List[dict] = []
    try:
        evs = _read_jsonl(wd / "events.jsonl")
        # Keep relevant events, stable order by (execute_tick, id)
        keep: List[dict] = []
        for e in evs:
            if not isinstance(e, dict):
                continue
            et = int(e.get("execute_tick") or 0)
            typ = str(e.get("type") or "")
            if typ not in ("BATTLE_RESOLVE", "RAID_RESOLVE", "SCOUT_RESOLVE", "EXPEDITION_RESOLVE"):
                continue
            payload = e.get("payload") if isinstance(e.get("payload"), dict) else {}
            a = str(payload.get("attacker_id") or payload.get("player_id") or "")
            d = str(payload.get("defender_id") or "")
            # Relevant if the player is a participant.
            if str(player_id) not in (a, d):
                continue
            keep.append(e)
        keep.sort(key=lambda x: (int(x.get("execute_tick") or 0), str(x.get("id") or "")))
        # Build travel entries with resolved coordinates.
        def _troop_hint(troops_any: Any) -> str:
            troops = troops_any if isinstance(troops_any, dict) else {}
            # MVP archetypes derived from existing battle_v1 units.
            try:
                m = int(troops.get("militia") or 0)
                a = int(troops.get("archer") or 0)
                s = int(troops.get("scout") or 0)
            except (TypeError, ValueError):
                return "infantry"
            # Deterministic winner by priority (scout > archer > militia) on ties.
            if s >= a and s >= m and s > 0:
                return "scout"
            if a >= m and a > 0:
                return "archer"
            return "infantry"

        for e in keep[:500]:
            payload = e.get("payload") if isinstance(e.get("payload"), dict) else {}
            typ = str(e.get("type") or "")
            execute_tick = int(e.get("execute_tick") or 0)
            # best-effort village ids
            av = payload.get("attacker_village_id") or payload.get("source_village_id")
            dv = payload.get("defender_village_id") or payload.get("target_village_id")
            # fallback: player's primary village
            if not av:
                av = village_id
            # coords
            src = _vxy(av)
            dst = _vxy(dv) if dv else None
            if dst is None:
                # Some events target tiles/POI.
                if "x" in payload and "y" in payload:
                    try:
                        dst = (int(payload.get("x") or 0), int(payload.get("y") or 0))
                    except (TypeError, ValueError):
                        dst = None
            if src is None or dst is None:
                continue
            sent_tick = int(payload.get("sent_tick") or 0)
            travel_ticks = int(payload.get("travel_ticks_scheduled") or payload.get("travel_ticks") or 0)
            if sent_tick <= 0:
                sent_tick = int(max(0, execute_tick - int(max(1, travel_ticks))))
            if travel_ticks <= 0:
                travel_ticks = int(max(1, execute_tick - sent_tick))
            total_ticks = int(max(1, travel_ticks))

            # Outbound (only if not yet resolved).
            if int(execute_tick) > int(tick):
                travels.append({
                    "schema": "travel_v1",
                    "phase": "outbound",
                    "event_id": str(e.get("id") or ""),
                    "type": typ,
                    "execute_tick": int(execute_tick),
                    "sent_tick": int(sent_tick),
                    "from_x": int(src[0]),
                    "from_y": int(src[1]),
                    "to_x": int(dst[0]),
                    "to_y": int(dst[1]),
                    "total_ticks": int(total_ticks),
                    "attacker_id": str(payload.get("attacker_id") or payload.get("player_id") or ""),
                    "defender_id": str(payload.get("defender_id") or ""),
                    "mission": str(payload.get("mission") or ""),
                    "troop_hint": _troop_hint(payload.get("troops")),
                })

            # Return leg (derived view): after resolve, before estimated return completes.
            # This is UI-only and does not mutate truth.
            return_sent = int(execute_tick)
            return_end = int(execute_tick) + int(total_ticks)
            if int(return_sent) <= int(tick) < int(return_end):
                travels.append({
                    "schema": "travel_v1",
                    "phase": "return",
                    "event_id": str(e.get("id") or ""),
                    "type": typ,
                    "execute_tick": int(return_end),
                    "sent_tick": int(return_sent),
                    "from_x": int(dst[0]),
                    "from_y": int(dst[1]),
                    "to_x": int(src[0]),
                    "to_y": int(src[1]),
                    "total_ticks": int(total_ticks),
                    "attacker_id": str(payload.get("attacker_id") or payload.get("player_id") or ""),
                    "defender_id": str(payload.get("defender_id") or ""),
                    "mission": "return",
                    "troop_hint": _troop_hint(payload.get("troops")),
                })

        # C7: project a scheduled NPC retaliation into the SAME derived travels[] so the existing
        # incoming/march UI shows it with an ETA (no parallel march system).
        try:
            from game.mvp.threat_retaliation_v1 import load_pending as _rt_load, retaliation_projection as _rt_proj
            # C7.2 (#1): event queue is authority — reconcile the mirror from events.jsonl (drop stale,
            # rebuild missing) before projecting, so status.travels never shows a phantom incoming.
            _rt_load(wd, world, int(tick), reconcile=True)
            _rt = _rt_proj(world, str(player_id), int(tick))
            if _rt:
                travels.append(_rt)
        except (OSError, ValueError, TypeError, KeyError) as _e:
            _ = _e  # best-effort projection; travels stays valid without it
        # Deterministic ordering and cap.
        travels.sort(key=lambda it: (int(it.get("sent_tick") or 0), str(it.get("phase") or ""), str(it.get("event_id") or "")))
        travels = travels[:200]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        travels = []

    # Active sieges (camp objects). Deterministic, bounded.
    sieges_view: List[dict] = []
    try:
        sdoc = _read_json(wd / "sieges.json") if (wd / "sieges.json").exists() else {}
        smap = sdoc.get("sieges") if isinstance(sdoc, dict) else None
        if isinstance(smap, dict):
            for sid, s in sorted(smap.items(), key=lambda kv: str(kv[0])):
                if not isinstance(s, dict):
                    continue
                if str(s.get("status")) != "active":
                    continue
                a = str(s.get("attacker_id") or "")
                d = str(s.get("defender_id") or "")
                if str(player_id) not in (a, d):
                    continue
                sieges_view.append({
                    "schema": "siege_view_v1",
                    "siege_id": str(sid),
                    "attacker_id": a,
                    "defender_id": d,
                    "target_x": int(s.get("target_x") or 0),
                    "target_y": int(s.get("target_y") or 0),
                    "progress_ticks": int(s.get("progress_ticks") or 0),
                    "required_ticks": int(s.get("required_ticks") or 1),
                    "breach_ready": bool(s.get("breach_ready")),
                    "tools": s.get("tools") if isinstance(s.get("tools"), dict) else {},
                })
        sieges_view = sieges_view[:200]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        sieges_view = []

    # alliance membership
    alliance_tag: str = ""
    alliance_name: str = ""
    alliance_role: str = ""
    alliance_members_count: int = 0
    try:
        from game.mvp.alliances import get_member_tag, load_alliances
        tag = get_member_tag(str(wd), player_id)
        if tag:
            alliances_doc = load_alliances(str(wd))
            alliances = alliances_doc.get("alliances") if isinstance(alliances_doc, dict) else {}
            alliance = alliances.get(tag) if isinstance(alliances, dict) else None
            if isinstance(alliance, dict):
                alliance_tag = str(tag)
                alliance_name = str(alliance.get("name") or "")
                roles = alliance.get("roles") or {}
                if isinstance(roles, dict):
                    alliance_role = str(roles.get(player_id) or "member")
                members = alliance.get("members") or []
                if isinstance(members, list):
                    alliance_members_count = len(members)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("STATUS_CLI_LOAD_FAILED") from e

    # recent reports (last 5) - minimal metadata for UI markers
    reports_recent: List[dict] = []
    try:
        rep_ids = list_reports_for_player(str(wd), player_id=player_id)
        if isinstance(rep_ids, list) and rep_ids:
            # B1: "recent" must mean recent-by-tick, not alphabetically-last-by-filename. Battle and
            # dungeon reports are hash-named (battle_<hash>), so the old last-5-by-filename could crowd a
            # just-happened dungeon result out behind production_*/scout_* reports — the player opened
            # Reports and saw NOTHING for a loss that ate their key + army. Order by the report's own
            # deterministic `tick`, read from the CACHED slim scan (std.6 keeps status IO bounded: this
            # adds NO extra full-report reads), then read only the newest 5 full docs.
            from game.mvp.reports_scan_cache_v1 import scan_reports as _scan_reports
            _tick_by_name: Dict[str, int] = {}
            for _nm, _sd in _scan_reports(str(wd)):
                if isinstance(_sd, dict):
                    try:
                        _tick_by_name[str(_nm)] = int(_sd.get("tick") or _sd.get("resolve_tick") or 0)
                    except (ValueError, TypeError):
                        _tick_by_name[str(_nm)] = 0
            _ordered = sorted((str(rid) for rid in rep_ids if isinstance(rid, str)),
                              key=lambda n: (int(_tick_by_name.get(n, 0)), n))
            last_ids = _ordered[-5:]
            last_ids.reverse()
            for rid in last_ids:
                try:
                    r = read_report(str(wd), rid)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    raise AssertionError("STATUS_CLI_REPORT_PARSE_FAILED") from e
                if not isinstance(r, dict):
                    continue
                meta = {"id": str(rid), "schema": str(r.get("schema") or "")}
                if "tick" in r:
                    try:
                        meta["tick"] = int(r.get("tick") or 0)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        meta["tick"] = 0
                if meta["schema"] == "battle_report_v1":
                    meta["kind"] = "battle"
                    meta["event_id"] = str(r.get("event_id") or "")
                    meta["from"] = str(r.get("from") or "")
                    meta["to"] = str(r.get("to") or "")
                    meta["winner"] = str(r.get("winner") or "")
                    meta["attacker_id"] = str(r.get("attacker_id") or "")
                    # C7.1 (C): defender identity + losses + retaliation flag for defender-side feed.
                    meta["defender_id"] = str(r.get("defender_id") or "")
                    meta["retaliation"] = bool(r.get("retaliation"))
                    _dl = (r.get("losses") or {}).get("defender") if isinstance(r.get("losses"), dict) else None
                    if isinstance(_dl, dict):
                        meta["defender_losses"] = {str(k): int(_dl.get(k) or 0) for k in sorted(_dl.keys(), key=lambda x: str(x)) if int(_dl.get(k) or 0)}
                    loot = r.get("loot") if isinstance(r.get("loot"), dict) else r.get("loot_summary")
                    if isinstance(loot, dict):
                        meta["loot"] = {str(k): int(loot.get(k) or 0) for k in sorted(loot.keys(), key=lambda x: str(x)) if int(loot.get(k) or 0)}
                        meta["loot_total"] = int(sum(int(loot.get(k, 0) or 0) for k in sorted(loot.keys(), key=lambda x: str(x))))
                    else:
                        meta["loot"] = {}
                        meta["loot_total"] = 0
                    # Combat depth (v650): attacker losses + survivors so the player feed can show the cost.
                    _losses = (r.get("losses") or {}).get("attacker") if isinstance(r.get("losses"), dict) else None
                    if isinstance(_losses, dict):
                        meta["attacker_losses"] = {str(k): int(_losses.get(k) or 0) for k in sorted(_losses.keys(), key=lambda x: str(x)) if int(_losses.get(k) or 0)}
                    _after = (r.get("units_after") or {}).get("attacker") if isinstance(r.get("units_after"), dict) else None
                    if isinstance(_after, dict):
                        meta["survivors"] = {str(k): int(_after.get(k) or 0) for k in sorted(_after.keys(), key=lambda x: str(x)) if int(_after.get(k) or 0)}
                    meta["resolve_tick"] = int(r.get("resolve_tick") or 0)
                    fb = r.get("first_blood")
                    if isinstance(fb, dict) and fb.get("schema") == "first_blood_reward_v1":
                        meta["first_blood"] = fb
                    # Forward the raid-win reward markers to the feed (they
                    # were being silently dropped by this projection).
                    if "hero_xp_gain" in r:
                        try:
                            meta["hero_xp_gain"] = int(r.get("hero_xp_gain") or 0)
                        except (OSError, ValueError, TypeError) as _e:
                            # Cosmetic surface; a bad int here must not fail
                            # the whole status read. Log for audit.
                            print("[OPS_WARN] status_cli_hero_xp_gain_parse_failed:", str(_e))
                    fwb = r.get("first_win_bounty")
                    if isinstance(fwb, dict):
                        meta["first_win_bounty"] = fwb
                elif meta["schema"] == "dungeon_report_v0":
                    meta["kind"] = "dungeon"
                elif meta["schema"] == "report_v0" and str(r.get("kind") or "") == "dungeon":
                    # CONTRACT art.7 (audit 2026-07-16 finding 2): dungeon RAID
                    # reports are written by dungeon_raid.py with schema
                    # "report_v0" + kind "dungeon". The schema-name-only mapping
                    # above dropped them to kind="other", which player_feed_v1
                    # then skipped — squad+key consumed, report on disk, player
                    # saw NOTHING. Project them like battles so the feed's
                    # dungeon branch renders a DUNGEON_RESULT.
                    meta["kind"] = "dungeon"
                    meta["event_id"] = str(r.get("event_id") or "")
                    # B1: carry the replay linkage so the feed item + the client's replay resolver can
                    # open the dungeon replay (win or loss), the same way a raid replays battle_<id>.
                    meta["replay_id"] = str(r.get("replay_id") or (f"battle_{r.get('event_id')}" if r.get("event_id") else ""))
                    meta["attacker_id"] = str(r.get("attacker_id") or "")
                    meta["winner"] = str(r.get("winner") or "")
                    meta["resolve_tick"] = int(r.get("tick") or 0)
                    loot = r.get("loot") if isinstance(r.get("loot"), dict) else {}
                    meta["loot"] = {str(k): int(loot.get(k) or 0) for k in sorted(loot.keys(), key=lambda x: str(x)) if int(loot.get(k) or 0)}
                    meta["loot_total"] = int(sum(int(loot.get(k, 0) or 0) for k in sorted(loot.keys(), key=lambda x: str(x))))
                    _dloss = r.get("attacker_losses") if isinstance(r.get("attacker_losses"), dict) else {}
                    meta["attacker_losses"] = {str(k): int(_dloss.get(k) or 0) for k in sorted(_dloss.keys(), key=lambda x: str(x)) if int(_dloss.get(k) or 0)}
                    for _fk in ("dungeon_room", "dungeon_tier", "x", "y"):
                        try:
                            meta[_fk] = int(r.get(_fk) or 0)
                        except (ValueError, TypeError):
                            meta[_fk] = 0
                elif meta["schema"] == "expedition_report_v0":
                    meta["kind"] = "expedition"
                elif meta["schema"] == "scout_report_v0":
                    meta["kind"] = "scout"
                elif meta["schema"] == "threat_report_v1":
                    meta["kind"] = "threat"
                    meta["player_id"] = str(r.get("player_id") or "")
                    meta["title"] = str(r.get("title") or "")
                    meta["threat"] = int(r.get("threat") or 0)
                    meta["new_level"] = str(r.get("new_level") or "") if r.get("new_level") is not None else ""
                    hs = r.get("hotspot")
                    if isinstance(hs, dict):
                        try:
                            meta["hotspot"] = {"x": int(hs.get("x") or 0), "y": int(hs.get("y") or 0)}
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                            meta["hotspot"] = None
                    else:
                        meta["hotspot"] = None
                else:
                    meta["kind"] = "other"
                reports_recent.append(meta)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        reports_recent = []

    # village list (for attack wizard)
    villages_all: List[dict] = []
    newbie_ticks = int(params.get("newbie_shield_ticks", 0) or 0)
    # KROK 31: Get alliance tags for village owners
    owner_alliance_tags = {}
    try:
        from game.mvp.alliances import get_member_tag
        for vid, vv in sorted(vs.items()):
            if not isinstance(vv, dict):
                continue
            owner_id = vv.get("owner_id")
            if owner_id:
                tag = get_member_tag(str(wd), str(owner_id))
                if tag:
                    owner_alliance_tags[vid] = tag
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("STATUS_CLI_LOAD_FAILED") from e
    
    for vid, vv in sorted(vs.items()):
        if not isinstance(vv, dict):
            continue
        founded = int(vv.get("founded_tick", vv.get("created_tick", 0)) or 0)
        village_data = {
            "id": vid,
            "owner_id": vv.get("owner_id"),
            "newbie_protection_until_tick": int(founded + newbie_ticks) if newbie_ticks > 0 else 0,
            "x": int(vv.get("x") or 0),
            "y": int(vv.get("y") or 0),
        }
        # KROK 31: Add alliance tag if owner is in alliance
        if vid in owner_alliance_tags:
            village_data["alliance_tag"] = owner_alliance_tags[vid]
        villages_all.append(village_data)

    # PvP info (best-effort; depends on engine state fields)
    pvp_state = (world.get("pvp") or {}) if isinstance(world.get("pvp"), dict) else {}
    cooldowns = pvp_state.get("attack_cooldowns") if isinstance(pvp_state.get("attack_cooldowns"), dict) else {}
    max_loot_percent = params.get("max_loot_percent")
    travel_time_ticks = params.get("travel_time_ticks")
    tick_interval_seconds = params.get("tick_interval_seconds")

    # Expedition knobs (from deterministic balance config, repo SSOT).
    exp_travel_ticks = 2
    exp_fatigue_limit = 60
    exp_regen_every = 2
    exp_regen_amount = 1
    try:
        repo_root = Path(__file__).resolve().parents[2]
        bal_path = repo_root / "game" / "config" / "mvp_balance.json"
        if bal_path.exists():
            bal = json.loads(bal_path.read_text(encoding="utf-8"))
            if isinstance(bal, dict):
                exp_travel_ticks = int(bal.get("expedition_travel_ticks") or exp_travel_ticks)
                exp_fatigue_limit = int(bal.get("expedition_fatigue_limit") or exp_fatigue_limit)
                exp_regen_every = int(bal.get("expedition_fatigue_regen_every_ticks") or exp_regen_every)
                exp_regen_amount = int(bal.get("expedition_fatigue_regen_amount") or exp_regen_amount)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("STATUS_CLI_LOAD_FAILED") from e

    # player's own newbie shield
    founded_self = int(v.get("founded_tick", v.get("created_tick", 0)) or 0) if isinstance(v, dict) else 0
    newbie_until_self = int(founded_self + newbie_ticks) if newbie_ticks > 0 else 0

    pvp = {
        "newbie_shield_ticks": newbie_ticks,
        "newbie_protection_until_tick": newbie_until_self,
        "attack_cooldowns": cooldowns,
        "attack_cooldown_ticks": int(params.get("attack_cooldown_ticks", 0) or 0),
        "max_loot_percent": max_loot_percent,
    }

    # Read the events tail ONCE and reuse it (events_recent, last_rejected, player_feed, target_deck)
    # instead of re-reading the whole events.jsonl 4x per status call. Per-consumer slices are kept
    # byte-identical to the previous separate reads, so status output (and golden) is unchanged.
    _events_tail = _tail_jsonl(wd / "events.jsonl", 800)
    events_recent = _events_tail[-5:]

    # Player-scoped most-recent rejection (UI feedback so a rejected action is never silent).
    # The quick/* and command endpoints queue optimistically and the tick may reject the command
    # (e.g. food_deficit) by emitting COMMAND_REJECTED. Surface the latest one for THIS player so
    # the client can toast "why it failed" + a fix hint. READ-ONLY; bounded tail scan.
    last_rejected = None
    try:
        for _ev in reversed(_events_tail):
            if not isinstance(_ev, dict) or str(_ev.get("type") or "") != "COMMAND_REJECTED":
                continue
            _pl = _ev.get("payload") if isinstance(_ev.get("payload"), dict) else {}
            if str(_pl.get("player_id") or "") != str(player_id):
                continue
            last_rejected = {
                "execute_tick": int(_ev.get("execute_tick") or 0),
                "id": str(_ev.get("id") or ""),
                "command_type": str(_pl.get("command_type") or ""),
                "reason": str(_pl.get("reason") or ""),
                "village_id": str(_pl.get("village_id") or ""),
            }
            break
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        last_rejected = None

    # Unified player feed (Blok 641): ONE truthful, completion-aware activity feed so the client
    # does not have to reconstruct "what happened" from events + reports + last_action separately.
    player_feed: List[dict] = []
    try:
        from game.mvp.player_feed_v1 import build_player_feed
        player_feed = build_player_feed(
            events=_events_tail[-400:],
            reports_recent=reports_recent,
            player_id=str(player_id),
            owned_village_ids=owned_ids,
            limit=15,
            villages=vs,
            player_militia=int((troops or {}).get("militia") or 0),
        )
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        player_feed = []

    # Economy-pressure brain (deeper depth — Smyčka 1): server-decided "why build next" from real
    # numbers (storage near cap / missing production / food throttling army / no barracks).
    economy_pressure: List[dict] = []
    try:
        from game.mvp.economy_pressure_v1 import compute_economy_pressure
        _ep_eff = _calculate_building_effects(v, params, world_seed=int(seed), player_doc=player_doc, world=world, world_config=_world_cfg_full) if isinstance(v, dict) else {}
        economy_pressure = compute_economy_pressure({
            "resources": resources, "caps": caps, "production": production,
            "buildings": _as_int_map(v.get("buildings") if isinstance(v, dict) else {}),
            "building_effects": _ep_eff,
        })
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        economy_pressure = []

    # World progress (v651): is the world advancing? (mode/tick/last_tick_error; client detects frozen).
    world_progress: dict = {}
    try:
        from game.mvp.world_progress_v1 import build_world_progress
        world_progress = build_world_progress(str(wd), world_tick=int(tick))
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        world_progress = {}

    # Quest rail (v649): the active real-condition objective + progress + reward + next preview.
    questline_id = "tutorial_v2"
    quest_rail: dict = {}
    try:
        from game.mvp.quests_v1 import build_quest_rail, resolve_player_questline
        _ql = resolve_player_questline(str(wd))
        questline_id = _ql
        quest_rail = build_quest_rail(str(wd), player_id=str(player_id), questline=_ql)
        # Phase C (second beat): when the primary questline is all_complete (rail
        # done), switch to the Depths chapter — the post-tutorial arc. The old
        # behavior returned `{all_complete: True}` and player_flow pinned one
        # hardcoded goal for the rest of the game; now the Depths rail drives
        # until IT is also all_complete (then the sandbox goal kicks in again).
        if (isinstance(quest_rail, dict)
                and quest_rail.get("all_complete")
                and _ql in ("tutorial_vs1", "tutorial_v2")):
            _depths = build_quest_rail(str(wd), player_id=str(player_id), questline="depths_v1")
            if isinstance(_depths, dict) and _depths.get("active_id"):
                # Depths chapter still has work — surface it as the rail. Carry
                # first_combat_done from the tutorial run so the anti-farm gate stays honest.
                _depths["first_combat_done"] = bool(quest_rail.get("first_combat_done") or _depths.get("first_combat_done"))
                _depths["prev_questline_id"] = _ql
                _depths["parent_all_complete"] = True
                quest_rail = _depths
                questline_id = "depths_v1"
            # else: Depths also all_complete (or unreadable) — keep the old envelope so player_flow
            # falls through to the sandbox "keep_growing" goal exactly as before.
        if isinstance(quest_rail, dict):
            quest_rail["questline_id"] = questline_id
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        quest_rail = {}

    # Target deck: server-ranked "what to attack/scout next" (fog-safe). Computed BEFORE player_flow so
    # the flow can recommend a REAL raid/scout target (never a tile the backend would reject).
    target_deck: List[dict] = []
    try:
        from game.mvp.target_deck_v1 import build_target_deck
        _scouted_xy: set = set()
        for _e in _events_tail[-400:]:
            if isinstance(_e, dict) and _e.get("type") == "SCOUT_REPORT":
                _p = _e.get("payload") if isinstance(_e.get("payload"), dict) else {}
                if str(_p.get("player_id") or "") == str(player_id) and _p.get("to_x") is not None and _p.get("to_y") is not None:
                    _scouted_xy.add(f"{int(_p.get('to_x'))},{int(_p.get('to_y'))}")
        _cands: List[dict] = []
        for _z in villages_all:
            if not isinstance(_z, dict) or str(_z.get("owner_id") or "") == str(player_id) or _z.get("id") == village_id:
                continue
            # Market trader is an npc_* owner but not a combat target — never pollute the raid deck.
            if str(_z.get("id") or "") == "v_npc_trader" or str(_z.get("owner_id") or "") == "npc_trader":
                continue
            _vx = vs.get(str(_z.get("id"))) if isinstance(vs, dict) else None
            _cands.append({"id": _z.get("id"), "owner_id": _z.get("owner_id"), "x": _z.get("x"), "y": _z.get("y"),
                           "name": _z.get("name"),
                           "troops": (_vx.get("troops") if isinstance(_vx, dict) else None)})
        _myv = vs.get(str(village_id)) if (village_id and isinstance(vs, dict)) else None
        _home = (int(_myv.get("x") or 0), int(_myv.get("y") or 0)) if isinstance(_myv, dict) else None
        target_deck = build_target_deck(candidates=_cands, player_militia=int((troops or {}).get("militia") or 0),
                                        scouted_xy=_scouted_xy, home_xy=_home)
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        target_deck = []

    # First combat loop: map UI must highlight the target deck (NPC camp), not a generic expedition tile.
    try:
        from game.mvp.map_guidance import apply_target_deck_map_guidance
        _fcd = bool(isinstance(quest_rail, dict) and quest_rail.get("first_combat_done"))
        map_guidance = apply_target_deck_map_guidance(
            map_guidance, target_deck=target_deck, first_combat_done=_fcd,
        )
    except (ImportError, OSError, ValueError, TypeError, KeyError, AssertionError):
        map_guidance = map_guidance

    # Claim suggestion: the nearest FREE tile the player can claim (territory growth) — feeds the
    # claim-tile quests so the player_flow can offer a one-click CLAIM_TILE instead of a guess.
    claim_suggestion = None
    try:
        from game.mvp.claim_suggestion_v1 import compute_claim_suggestion
        _pv = vs.get(str(village_id)) if (village_id and isinstance(vs, dict)) else None
        _vxy = (int(_pv.get("x") or 0), int(_pv.get("y") or 0)) if isinstance(_pv, dict) else None
        _tiles_doc = _read_json_safe(wd / "tiles.json", {"owners": {}})
        _owners = (_tiles_doc.get("owners") if isinstance(_tiles_doc, dict) else {}) or {}
        _occ = {(int(_z.get("x") or 0), int(_z.get("y") or 0)) for _z in villages_all if isinstance(_z, dict)}
        claim_suggestion = compute_claim_suggestion(
            village_xy=_vxy, tile_owners=_owners, occupied_xy=_occ, player_id=str(player_id))
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        claim_suggestion = None

    market_suggestion: dict = {}
    try:
        from game.mvp.market_npc_offer_v1 import find_npc_open_offer, npc_trade_rates, suggest_player_create_offer
        _mkt = _read_json_safe(wd / "market.json", {"offers": {}})
        _npc_g, _npc_w = npc_trade_rates(world_seed=int(seed))
        _pc = suggest_player_create_offer(resources)
        market_suggestion = {
            "npc_give": _npc_g, "npc_want": _npc_w,
            "npc_offer_id": find_npc_open_offer(_mkt if isinstance(_mkt, dict) else {}),
            "player_create": {"give": _pc[0], "get": _pc[1]} if _pc else None,
        }
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        market_suggestion = {}

    dungeon_suggestion = None
    try:
        from game.mvp.dungeon_suggestion_v1 import compute_dungeon_suggestion
        from game.mvp.world_config import load_world_config
        _fung_early = _load_items_fungible_for_player(wd, player_id=player_id)
        _keys_early = {str(k): int(v) for k, v in (_fung_early or {}).items()
                       if str(k).startswith("key/") and int(v or 0) > 0}
        _cfg = load_world_config(str(wd))
        _pve = (_cfg.get("pve") if isinstance(_cfg, dict) else {}) or {}
        _req_key = bool(_pve.get("require_dungeon_key", False))
        dungeon_suggestion = compute_dungeon_suggestion(
            map_guidance=map_guidance, keys_owned=_keys_early, require_key=_req_key)
        # P5 (2026-07-20): with a key in hand and NO scanned dungeon, guidance
        # used to fall through to "explore" and the player was never routed.
        # Offer the scan target instead so the rail can send the scout.
        if dungeon_suggestion is None and _keys_early:
            from game.mvp.dungeon_suggestion_v1 import nearest_dungeon_tile
            _seed0 = str((_read_json_safe(wd / "world.json", {}) or {}).get("seed") or "1")
            _pdoc0 = _read_json_safe(wd / "players.json", {}) or {}
            _me0 = ((_pdoc0.get("players") or {}).get(str(player_id)) or {})
            dungeon_scan_suggestion = nearest_dungeon_tile(
                _seed0, int(_me0.get("x") or 0), int(_me0.get("y") or 0))
        else:
            dungeon_scan_suggestion = None
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        dungeon_suggestion = None
        dungeon_scan_suggestion = None

    salvage_suggestion = None
    try:
        from game.mvp.salvage_suggestion_v1 import compute_salvage_suggestion
        salvage_suggestion = compute_salvage_suggestion(workdir=str(wd), player_id=str(player_id))
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        salvage_suggestion = None

    craft_suggestion = None
    try:
        from game.mvp.craft_suggestion_v1 import compute_craft_shard_suggestion
        craft_suggestion = compute_craft_shard_suggestion(workdir=str(wd), player_id=str(player_id))
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        craft_suggestion = None

    active_expeditions = _load_active_expeditions(wd, player_id=str(player_id), tick=int(tick))

    production_context: dict = {"world_seed": int(seed), "ruleset_params": dict(params)}
    try:
        from game.mvp.world_config import load_world_config
        production_context["world_config"] = load_world_config(str(wd))
    except (ImportError, OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        production_context["world_config"] = {}

    # Unified player flow: ONE decision-oriented player state (phase / goal / actions / results /
    # warnings / quest rail) so the client renders next-step directly instead of stitching sources.
    # Hero + inventory are loaded here, ABOVE player_flow, because the flow needs
    # them to decide its guided actions (2026-07-20: the expedition and equip
    # actions read `hero`/`inventory`, and silently offered nothing — or the wrong
    # step — while these keys were absent from the dict below).
    hero_summary = _load_hero_for_player(wd, player_id=player_id, tick=int(tick))
    research_surface, research_active, research_queue = _load_research_surface(
        wd, v, player_id=str(player_id), tick=int(tick))
    inventory_summary = _load_inventory_for_player(wd, player_id=player_id)

    # #4b: the guided flow needs the threat block (inbound cancellable + AFFORDABLE strike) to offer a
    # PATROL defense CTA. Compute it HERE (travels are ready) and hand it into build_player_flow; the
    # final envelope reuses this same object so status.threat and player_flow can never disagree. The
    # village food gates can_patrol so the CTA is never a dead click when the player can't afford PATROL.
    threat_block = _threat_summary_block(
        world, str(player_id), travels,
        village_food=int((resources or {}).get("food") or 0) if isinstance(resources, dict) else 0)

    player_flow: dict = {}
    try:
        from game.mvp.player_flow_v1 import build_player_flow
        player_flow = build_player_flow({
            "tick": tick, "village_id": (village_id or None),
            # B9: the village MUST carry militia_gear — the guided dungeon party sizes itself as
            # cap - equipped_gear_bodies, and the arm step's "(x/5)" counter reads the equipped count.
            # Omitting it made both gear-blind (recommended_militia = cap → squad_too_large; counter
            # frozen at 0/5) even though the flow logic was correct (2026-07-26 faithful drive).
            "village": {"id": village_id, "resources": resources,
                        "buildings": _as_int_map(v.get("buildings") if isinstance(v, dict) else {}),
                        "militia_gear": _as_int_map(v.get("militia_gear")
                                                    if isinstance(v, dict) and isinstance(v.get("militia_gear"), dict) else {})},
            "troops": troops, "queues": queues, "economy_pressure": economy_pressure,
            "player_feed": player_feed, "last_rejected": last_rejected, "map_guidance": map_guidance,
            "quest_rail": quest_rail, "world_progress": world_progress, "target_deck": target_deck,
            "threat": threat_block,
            "hero": hero_summary,
            # unitgear the expedition granted; the arm-a-villager action needs it
            "items_fungible": _load_items_fungible_for_player(wd, player_id=player_id),
            "research_surface": research_surface,
            "inventory": inventory_summary,
            "active_expeditions": active_expeditions,
            "claim_suggestion": claim_suggestion,
            "market_suggestion": market_suggestion,
            "dungeon_suggestion": dungeon_suggestion,
            "dungeon_scan_suggestion": dungeon_scan_suggestion,
            "salvage_suggestion": salvage_suggestion,
            "craft_suggestion": craft_suggestion,
            "vertical_slice": vs_cfg,
        }, player_id=str(player_id))
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        player_flow = {}

    retention_surface: dict = {}
    try:
        from game.mvp.retention_hooks_v1 import build_retention_surface
        retention_surface = build_retention_surface(
            str(wd),
            player_id=str(player_id),
            tick=int(tick),
            queues=queues,
            travels=travels,
            quest_rail=quest_rail if isinstance(quest_rail, dict) else {},
            player_flow=player_flow if isinstance(player_flow, dict) else {},
        )
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        retention_surface = {}

    social_surface: dict = {}
    try:
        from game.mvp.social_surface_v1 import build_social_surface
        _al = {"tag": alliance_tag, "name": alliance_name, "role": alliance_role} if alliance_tag else None
        social_surface = build_social_surface(
            str(wd),
            player_id=str(player_id),
            village_id=(village_id or None),
            alliance=_al,
        )
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        social_surface = {}

    content_arc: dict = {}
    try:
        from game.mvp.content_arc_v1 import build_content_arc
        _sm = (player_flow.get("session_moment") or {}) if isinstance(player_flow, dict) else {}
        # Durable win counter (player_stats.json, written at battle
        # resolution) — the rolling feed alone made stats.raids_won revert
        # to 0 once the victory scrolled out (CONTRACT std.4, 2026-07-17).
        _wins_durable = 0
        try:
            _ps = json.loads((wd / "player_stats.json").read_text(encoding="utf-8"))
            _psrec = ((_ps.get("players") or {}) if isinstance(_ps, dict) else {}).get(str(player_id)) or {}
            _wins_durable = int(_psrec.get("wins") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
            _wins_durable = 0
        content_arc = build_content_arc(
            session_phase=str(_sm.get("phase") or ""),
            quest_rail=quest_rail if isinstance(quest_rail, dict) else {},
            player_feed=player_feed if isinstance(player_feed, list) else [],
            tiles_claimed=int((claim_suggestion or {}).get("tiles_owned") or 0),
            wins_durable=_wins_durable,
        )
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        content_arc = {}

    midgame_surface: dict = {}
    try:
        from game.mvp.midgame_surface_v1 import build_midgame_surface
        _sm = (player_flow.get("session_moment") or {}) if isinstance(player_flow, dict) else {}
        midgame_surface = build_midgame_surface(
            content_arc=content_arc,
            player_feed=player_feed if isinstance(player_feed, list) else [],
            session_moment=_sm,
            market_suggestion=market_suggestion if isinstance(market_suggestion, dict) else {},
            salvage_suggestion=salvage_suggestion if isinstance(salvage_suggestion, dict) else None,
            craft_suggestion=craft_suggestion if isinstance(craft_suggestion, dict) else None,
            dungeon_suggestion=dungeon_suggestion if isinstance(dungeon_suggestion, dict) else None,
        )
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        midgame_surface = {}

    mafia_surface: dict = {}
    try:
        from game.mvp.mafia_surface_v1 import build_mafia_surface
        _blds = _as_int_map(v.get("buildings") if isinstance(v, dict) else {})
        mafia_surface = build_mafia_surface(
            world=world if isinstance(world, dict) else {},
            player_id=str(player_id),
            tick=int(tick),
            village_buildings=_blds,
            villages_doc=villages_doc if isinstance(villages_doc, dict) else {},
            own_village_id=str(village_id or ""),
        )
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        mafia_surface = {}

    alliance_season_surface: dict = {}
    try:
        from game.mvp.alliance_season_surface_v1 import build_alliance_season_surface
        _sm = (player_flow.get("session_moment") or {}) if isinstance(player_flow, dict) else {}
        _soc = social_surface if isinstance(social_surface, dict) else {}
        _wseason = (world.get("season") or {}) if isinstance(world, dict) else {}
        _start = int(_wseason.get("start_tick") or 0)
        _length = int(_wseason.get("length_ticks") or 0)
        _end = int(_start + _length) if _length > 0 else _start
        _ticks_left = max(0, int(_end) - int(tick))
        alliance_season_surface = build_alliance_season_surface(
            str(wd),
            player_id=str(player_id),
            in_alliance=bool(_soc.get("in_alliance")),
            rank=int(_soc.get("rank") or 0),
            raids_won=int(_sm.get("raids_won") or 0),
            season_id=str(_wseason.get("season_id") or "") or None,
            ticks_left=_ticks_left,
        )
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        alliance_season_surface = {}

    governance_surface: dict = {}
    try:
        from game.mvp.governance_surface_v1 import build_governance_surface
        from game.mvp.governance_read import list_active_proposals
        from game.mvp.season_buff_vote_v1 import build_season_buff_vote_surface

        _arc_act = int(content_arc.get("act") or 1) if isinstance(content_arc, dict) else 1
        _gov_props = list_active_proposals(world if isinstance(world, dict) else {})
        _sbv = build_season_buff_vote_surface(
            world if isinstance(world, dict) else {},
            player_id=str(player_id),
            act=_arc_act,
        )
        governance_surface = build_governance_surface(
            world=world if isinstance(world, dict) else {},
            content_arc=content_arc if isinstance(content_arc, dict) else {},
            dao_proposals_count=len(_gov_props),
            season_buff_vote=_sbv,
        )
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        governance_surface = {}

    fungible = _load_items_fungible_for_player(wd, player_id=player_id)
    shards = _load_salvage_shards_for_player(wd, player_id=player_id)

    # D2 gear projections (server-derived; mirrors of the authoritative combat
    # bonus and Gear Law craft recipes — the client never derives these).
    gear_combat_summary: Dict[str, Any] = {"damage_bonus_pct": 0, "items": []}
    gear_crafting_summary: Dict[str, Any] = {"shards": {}, "recipes": []}
    try:
        from game.gear.hero_gear_projection_v1 import combat_projection, crafting_projection
        _gear_repo_root = Path(__file__).resolve().parents[2]
        gear_combat_summary = combat_projection(workdir=str(wd), player_id=str(player_id), repo_root=_gear_repo_root)
        gear_crafting_summary = crafting_projection(workdir=str(wd), player_id=str(player_id), repo_root=_gear_repo_root)
    except (OSError, ValueError, TypeError, KeyError, ImportError):
        gear_combat_summary = {"damage_bonus_pct": 0, "items": []}
        gear_crafting_summary = {"shards": {}, "recipes": []}

    # D3 squad gear projection (server-derived; shared combat truth with battle).
    squad_gear_summary: Dict[str, Any] = {}
    try:
        from game.gear.squad_gear_projection_v1 import squad_gear_projection
        squad_gear_summary = squad_gear_projection(
            workdir=str(wd), player_id=str(player_id),
            repo_root=Path(__file__).resolve().parents[2])
    except (OSError, ValueError, TypeError, KeyError, ImportError):
        squad_gear_summary = {}

    # Convenience splits (UI-only)
    keys_owned: Dict[str, int] = {}
    unitgear_owned: Dict[str, int] = {}
    for k in sorted(fungible.keys(), key=lambda x: str(x)):
        vqty = int(fungible.get(k) or 0)
        if vqty <= 0:
            continue
        if str(k).startswith("key/"):
            keys_owned[str(k)] = vqty
        if str(k).startswith("unitgear/"):
            unitgear_owned[str(k)] = vqty

    # KROK 78: Weekly stats (backend truth)
    # KROK 133: Weekly badge thresholds (single source of truth)
    stats_weekly = {}
    weekly_badges = []
    weekly_thresholds = {}
    try:
        from game.mvp.weekly_stats import get_weekly_stats, get_weekly_badges, WEEKLY_BADGE_THRESHOLDS
        stats_weekly = get_weekly_stats(str(wd), player_id, tick)
        weekly_badges = get_weekly_badges(str(wd), player_id, tick)
        weekly_thresholds = WEEKLY_BADGE_THRESHOLDS
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        stats_weekly = {"raid_wins": 0, "dungeon_clears": 0, "trades": 0, "votes": 0}
        weekly_badges = []
        weekly_thresholds = {"raid_wins": 5, "dungeon_clears": 3, "trades": 10, "votes": 5}

    # KROK 176: Weekly quest/chest status (config-gated, UI-facing)
    # This is read-only and must never break /api/game/status.
    weekly_quest: Dict[str, Any] = {"enabled": False}
    try:
        from game.mvp.weekly_rewards_v1 import compute_weekly_quest_status
        weekly_quest = compute_weekly_quest_status(str(wd), player_id=str(player_id))
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        weekly_quest = {"enabled": False}

    # UI-only magic content: battle spells list + deterministic alchemy recipes.
    # This is NOT truth; it is static content used to render menus.
    magic_ui: Dict[str, Any] = {"battle_spells": {}, "alchemy_recipes": {}, "alchemy_by_scroll": {}}
    try:
        repo_root = Path(__file__).resolve().parents[2]
        bs_p = repo_root / "game" / "content" / "battle" / "battle_spells_v1.json"
        if bs_p.exists():
            bs = json.loads(bs_p.read_text(encoding="utf-8"))
            if isinstance(bs, dict) and isinstance(bs.get("spells"), dict):
                # Minimal spell metadata for UI gating.
                spells_out: Dict[str, Any] = {}
                for sk in sorted(bs["spells"].keys(), key=lambda x: str(x)):
                    cfg = bs["spells"].get(sk)
                    if not isinstance(cfg, dict):
                        continue
                    gate = cfg.get("gate") if isinstance(cfg.get("gate"), dict) else {}
                    spells_out[str(sk)] = {
                        "phase": str(cfg.get("phase") or ""),
                        "cooldown_ticks": int(cfg.get("cooldown_ticks") or 0),
                        "requires_item": str(gate.get("requires_item") or ""),
                    }
                magic_ui["battle_spells"] = spells_out
        al_p = repo_root / "game" / "content" / "magic" / "alchemy_v1.json"
        if al_p.exists():
            al = json.loads(al_p.read_text(encoding="utf-8"))
            recs = al.get("recipes") if isinstance(al, dict) else None
            if isinstance(recs, dict):
                out_recs: Dict[str, Any] = {}
                by_scroll: Dict[str, Any] = {}
                for rk in sorted(recs.keys(), key=lambda x: str(x)):
                    spec = recs.get(rk)
                    if not isinstance(spec, dict):
                        continue
                    inputs = spec.get("inputs") if isinstance(spec.get("inputs"), dict) else {}
                    out_scroll = str(spec.get("out_scroll") or "")
                    out_recs[str(rk)] = {
                        "inputs": {str(k): int(v or 0) for k, v in sorted(inputs.items(), key=lambda kv: str(kv[0]))},
                        "out_scroll": out_scroll,
                        "learn_spell": str(spec.get("learn_spell") or ""),
                    }
                    if out_scroll:
                        if out_scroll not in by_scroll:
                            by_scroll[out_scroll] = []
                        by_scroll[out_scroll].append(str(rk))
                for k in sorted(by_scroll.keys(), key=lambda x: str(x)):
                    by_scroll[k] = sorted([str(x) for x in by_scroll.get(k) or [] if str(x).strip()])
                magic_ui["alchemy_recipes"] = out_recs
                magic_ui["alchemy_by_scroll"] = by_scroll

        # Enrich battle spell metadata with hero unlock state (spellbook + required item).
        learned_set = set([str(x) for x in (hero_summary.get("spellbook") if isinstance(hero_summary, dict) else []) if str(x).strip()])
        inv_counts = hero_summary.get("inventory_counts") if isinstance(hero_summary, dict) else {}
        if not isinstance(inv_counts, dict):
            inv_counts = {}
        bs_out = magic_ui.get("battle_spells") if isinstance(magic_ui.get("battle_spells"), dict) else {}
        for sk in sorted(bs_out.keys(), key=lambda x: str(x)):
            meta = bs_out.get(sk)
            if not isinstance(meta, dict):
                continue
            req = str(meta.get("requires_item") or "")
            # Items can appear as scroll:* or staff:*; some paths also use item:*
            have_item = 0
            if req:
                have_item += int(inv_counts.get(f"scroll:{req}", 0) or 0)
                have_item += int(inv_counts.get(f"staff:{req}", 0) or 0)
                have_item += int(inv_counts.get(f"item:{req}", 0) or 0)
            learned = str(sk) in learned_set
            # Default policy: battle spells must be learned unless they have no gate.
            requires_learn = True if req else False
            unlocked = (learned or (not requires_learn)) and ((have_item > 0) if req else True)
            meta["learned"] = bool(learned)
            meta["requires_learn"] = bool(requires_learn)
            meta["have_item_qty"] = int(have_item)
            meta["unlocked"] = bool(unlocked)
            # Source hint: if the required item is produced by alchemy, surface the recipe keys.
            if req and isinstance(magic_ui.get("alchemy_by_scroll"), dict) and req in magic_ui.get("alchemy_by_scroll"):
                meta["alchemy_recipes"] = list(magic_ui.get("alchemy_by_scroll").get(req) or [])
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        magic_ui = {"battle_spells": {}, "alchemy_recipes": {}, "alchemy_by_scroll": {}}

    # UI-only crafting content: unitgear recipes for Armory UI.
    # This is NOT truth; it is static content used to render menus.
    crafting_ui: Dict[str, Any] = {"unitgear_recipes": {}}
    try:
        repo_root = Path(__file__).resolve().parents[2]
        ug_path = repo_root / "game" / "content" / "crafting" / "unitgear_recipes_v1.json"
        if ug_path.exists():
            ug = json.loads(ug_path.read_text(encoding="utf-8"))
            recs = ug.get("recipes") if isinstance(ug, dict) else None
            if isinstance(recs, dict):
                out: Dict[str, Any] = {}
                for bp_id in sorted(recs.keys(), key=lambda x: str(x)):
                    spec = recs.get(bp_id)
                    if not isinstance(spec, dict):
                        continue
                    inputs = spec.get("inputs") if isinstance(spec.get("inputs"), dict) else {}
                    output = spec.get("output") if isinstance(spec.get("output"), dict) else {}
                    req_bld = spec.get("requires_building") if isinstance(spec.get("requires_building"), dict) else {}
                    out[str(bp_id)] = {
                        "inputs": {str(k): int(v or 0) for k, v in sorted(inputs.items(), key=lambda kv: str(kv[0]))},
                        "output_item_id": str(output.get("item_id") or ""),
                        "output_qty": int(output.get("quantity") or 1),
                        "requires_building": {str(k): int(v or 0) for k, v in sorted(req_bld.items(), key=lambda kv: str(kv[0]))},
                    }
                crafting_ui["unitgear_recipes"] = out
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        crafting_ui = {"unitgear_recipes": {}}

    # === UI-only recommendations ===
    # Provide deterministic "what to do next" hints without forcing players into advanced/DAO/P2E panels.
    # These are READ-ONLY hints derived from truth + content.
    # Shape:
    #   {
    #     kind: str,
    #     label: str,
    #     detail?: str,
    #     target: Literal['spell_lab','armory','inventory','map','map_dungeon'],
    #     actions: List[{id,label,target,payload?}],
    #     missing?: {item_id: {have:int, need:int}},
    #   }
    recommendations: List[dict] = []
    try:
        # Helper: check if a dict of costs is satisfied by a counts map.
        def _has_costs(counts_map: Any, costs: Dict[str, int]) -> bool:
            if not isinstance(counts_map, dict):
                return False
            for k, need in sorted(costs.items(), key=lambda kv: str(kv[0])):
                have = int(counts_map.get(k) or 0)
                if have < int(need):
                    return False
            return True

        def _missing_map(counts_map: Any, costs: Dict[str, int]) -> Dict[str, dict]:
            out: Dict[str, dict] = {}
            if not isinstance(counts_map, dict):
                counts_map = {}
            for k, need in sorted(costs.items(), key=lambda kv: str(kv[0])):
                have = int(counts_map.get(k) or 0)
                if have < int(need):
                    out[str(k)] = {"have": int(have), "need": int(need)}
            return out

        # Counts available to the player.
        counts_f = {str(k): int(fungible.get(k) or 0) for k in sorted(fungible.keys(), key=lambda x: str(x))}
        hero_counts = hero_summary.get("inventory_counts") if isinstance(hero_summary, dict) else {}

        # (1) Spell Lab: recommend the best next alchemy recipe.
        al_recipes = magic_ui.get("alchemy_recipes") if isinstance(magic_ui.get("alchemy_recipes"), dict) else {}
        battle_spells = magic_ui.get("battle_spells") if isinstance(magic_ui.get("battle_spells"), dict) else {}
        # Priority: recipes that unlock not-yet-learned battle spells.
        for rk in sorted(al_recipes.keys(), key=lambda x: str(x)):
            spec = al_recipes.get(rk)
            if not isinstance(spec, dict):
                continue
            inputs = spec.get("inputs") if isinstance(spec.get("inputs"), dict) else {}
            out_scroll = str(spec.get("out_scroll") or "")
            learn_spell = str(spec.get("learn_spell") or "")
            if not out_scroll and not learn_spell:
                continue
            inputs_i = {str(k): int(v or 0) for k, v in inputs.items()}
            missing = _missing_map(hero_counts, inputs_i)

            # Only recommend if it unlocks a battle spell not yet learned.
            if learn_spell and (learn_spell in battle_spells):
                meta = battle_spells.get(learn_spell)
                if isinstance(meta, dict) and bool(meta.get("learned")):
                    continue
            # Prefer craftable recipes.
            craftable = (len(missing) == 0) and _has_costs(hero_counts, inputs_i)
            if not craftable:
                # Still offer a roadmap hint if it unlocks a missing battle spell.
                if learn_spell and (learn_spell in battle_spells):
                    recommendations.append({
                        "kind": "alchemy_roadmap",
                        "label": f"Discover spell via {rk}",
                        "detail": ("Missing ingredients" if missing else ""),
                        "target": "spell_lab",
                        "recipe_key": str(rk),
                        "learn_spell": learn_spell,
                        "out_scroll": out_scroll,
                        "missing": missing,
                        "actions": [
                            {"id": "open_spell_lab", "label": "Open Spell Lab", "target": "spell_lab", "payload": {"recipe_key": str(rk)}},
                            {"id": "go_pve", "label": "Go get ingredients", "target": "map", "payload": {"hint": "pve_ingredients"}},
                        ],
                    })
                continue

            recommendations.append({
                "kind": "alchemy_ready",
                "label": f"Alchemy ready: {rk}",
                "detail": (f"Unlock {learn_spell}" if learn_spell else ""),
                "target": "spell_lab",
                "recipe_key": str(rk),
                "learn_spell": learn_spell,
                "out_scroll": out_scroll,
                "actions": [
                    {"id": "combine", "label": "Combine", "target": "spell_lab", "payload": {"recipe_key": str(rk)}},
                    {"id": "go_fight", "label": "Go fight", "target": "map", "payload": {"hint": "use_spell"}},
                ],
            })
            break

        # (2) Armory: recommend craftable unitgear, otherwise show roadmap.
        # Blueprints are stored in fungible items as bp/*
        bp_ids = [k for k in counts_f.keys() if str(k).startswith("bp/") and int(counts_f.get(k) or 0) > 0]
        if bp_ids:
            recs = crafting_ui.get("unitgear_recipes") if isinstance(crafting_ui.get("unitgear_recipes"), dict) else {}
            for bp in sorted(bp_ids, key=lambda x: str(x)):
                spec = recs.get(bp)
                if not isinstance(spec, dict):
                    continue
                inputs = spec.get("inputs") if isinstance(spec.get("inputs"), dict) else {}
                inputs_i = {str(k): int(v or 0) for k, v in inputs.items()}
                missing = _missing_map(counts_f, inputs_i)
                craftable = (len(missing) == 0) and _has_costs(counts_f, inputs_i)
                if craftable:
                    recommendations.append({
                        "kind": "armory_ready",
                        "label": f"Armory ready: craft {bp}",
                        "target": "armory",
                        "blueprint_id": str(bp),
                        "output_item_id": str(spec.get("output_item_id") or ""),
                        "actions": [
                            {"id": "craft", "label": "Craft", "target": "armory", "payload": {"blueprint_id": str(bp), "quantity": 1}},
                            {"id": "equip", "label": "Equip villagers", "target": "armory", "payload": {"mode": "equip"}},
                            {"id": "go_fight", "label": "Go fight", "target": "map", "payload": {"hint": "use_unitgear"}},
                        ],
                    })
                    break
                # Roadmap hint (first bp only)
                recommendations.append({
                    "kind": "armory_roadmap",
                    "label": f"Armory: missing mats for {bp}",
                    "detail": "Missing ingredients",
                    "target": "armory",
                    "blueprint_id": str(bp),
                    "output_item_id": str(spec.get("output_item_id") or ""),
                    "missing": missing,
                    "actions": [
                        {"id": "open_armory", "label": "Open Armory", "target": "armory", "payload": {"blueprint_id": str(bp)}},
                        {"id": "go_pve", "label": "Go get mats", "target": "map", "payload": {"hint": "pve_mats"}},
                    ],
                })
                break

        # (3) Dungeon: if player has any keys, recommend trying a dungeon.
        if isinstance(keys_owned, dict):
            for k in sorted(keys_owned.keys(), key=lambda x: str(x)):
                if int(keys_owned.get(k) or 0) > 0:
                    recommendations.append({
                        "kind": "pve",
                        "label": "Use a dungeon key",
                        "target": "map_dungeon",
                        "key_id": str(k),
                        "actions": [
                            {"id": "open_map", "label": "Open Map", "target": "map", "payload": {"focus": "dungeon"}},
                        ],
                    })
                    break

        # (4) After a recent battle with loot, recommend checking upgrades.
        if reports_recent:
            r0 = reports_recent[0] if isinstance(reports_recent[0], dict) else {}
            if str(r0.get("kind") or "") in ("battle", "dungeon", "expedition"):
                loot_total = int(r0.get("loot_total") or 0)
                if loot_total > 0:
                    recommendations.append({
                        "kind": "post_battle",
                        "label": "Review loot & upgrade",
                        "target": "inventory",
                        "report_id": str(r0.get("id") or ""),
                        "actions": [
                            {"id": "open_inventory", "label": "Inventory", "target": "inventory", "payload": {}},
                            {"id": "open_spell_lab", "label": "Spell Lab", "target": "spell_lab", "payload": {}},
                            {"id": "open_armory", "label": "Armory", "target": "armory", "payload": {}},
                        ],
                    })

        # (5) Equip prompt: if player owns unitgear and has villagers, recommend equipping.
        if isinstance(unitgear_owned, dict):
            owns_any = any(int(unitgear_owned.get(k) or 0) > 0 for k in unitgear_owned.keys())
            if owns_any and isinstance(vill_small, dict) and int(vill_small.get("total") or 0) > 0:
                recommendations.append({
                    "kind": "equip",
                    "label": "Equip villagers with unitgear",
                    "target": "armory",
                    "actions": [
                        {"id": "equip", "label": "Equip", "target": "armory", "payload": {"mode": "equip"}},
                        {"id": "go_fight", "label": "Go fight", "target": "map", "payload": {"hint": "after_equip"}},
                    ],
                })
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        recommendations = []

    faction_id = str(player_doc.get("faction_id") or "").strip() or "ferrogoth"

    dungeon_keys = sum(int(v) for v in keys_owned.values()) if isinstance(keys_owned, dict) else 0
    # A6: does tier-gating even apply? Only when the hero model is enabled does a
    # tier-2+ key need commander level 2 (or gear). On a hero-model-OFF world every
    # key is usable, so the client must not invent a level requirement. Read the
    # SAME flag the real gate reads (dungeon_hero_model_v1.tier_locked); cheap cfg
    # flag, no gear I/O in the hot status path.
    try:
        from game.mvp.dungeon_hero_model_v1 import hero_model_enabled as _hme_status
        _dungeon_key_tier_gating = bool(_hme_status(
            (_world_cfg_full.get("dungeon") or {}) if isinstance(_world_cfg_full, dict) else {}))
    except (ImportError, TypeError, AttributeError, KeyError):
        _dungeon_key_tier_gating = False

    gear_by_role: Dict[str, int] = {}
    try:
        from game.mvp.gear_role_surface_v1 import compute_gear_by_role
        gear_by_role = compute_gear_by_role(unitgear_owned)
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        gear_by_role = {}


    return {
        # Legacy/compat fields (keep tests and older clients working)
        "tick": tick,
        "player_id": str(player_id),
        "village_id": (village_id or None),
        "has_village": bool(village_id),
        # Multi-Village Phase 1 (2026-07-13): every village this player owns,
        # for a village switcher. "village"/"village_id" above describe only
        # the active one (default first, or the requested active_village_id).
        "villages": owned_villages_summary,
        "faction_id": faction_id,
        "weekly_quest": weekly_quest,
        "world": {
            "tick": tick,
            "seed": seed,
            "frozen": frozen,
            "proof_hash": proof,
            "tick_interval_seconds": tick_interval_seconds,
            "travel_time_ticks": travel_time_ticks,
            "expedition_travel_ticks": exp_travel_ticks,
            "expedition_fatigue_limit": exp_fatigue_limit,
            "expedition_fatigue_regen_every_ticks": exp_regen_every,
            "expedition_fatigue_regen_amount": exp_regen_amount,
        },
        # Server-authoritative map guidance (READ-ONLY, no POI leaks).
        "map_guidance": map_guidance,
        "village": {
            "exists": bool(village_id),
            "missing_reason": "" if village_id else "no_village",
            "id": village_id,
            "resources": resources,
            "caps": caps,
            "production": production,
            # KROK 45: Building effects summary
            "buildings": _as_int_map(v.get("buildings") if isinstance(v, dict) else {}),
            # field_slots_v1: per-ring-slot field levels (derived read-only for legacy villages).
            "field_slots": _project_field_slots(v) if isinstance(v, dict) else {},
            "building_effects": _calculate_building_effects(v, params, world_seed=int(seed), player_doc=player_doc, world=world, world_config=_world_cfg_full) if isinstance(v, dict) else {},
            "building_projections": _building_projections(v, player_doc, world, _world_cfg_full, params, _tile_for_guidance) if isinstance(v, dict) else {},
            # D3: equipped squad state (unitgear unit counts) — army UI truth.
            "militia_gear": _as_int_map(v.get("militia_gear") if isinstance(v, dict) and isinstance(v.get("militia_gear"), dict) else {}),
            "villagers": vill_small,
            "x": int(v.get("x") or 0) if isinstance(v, dict) else 0,
            "y": int(v.get("y") or 0) if isinstance(v, dict) else 0,
            "tile_resources": dict(v.get("tile_resources") or {}) if isinstance(v, dict) and isinstance(v.get("tile_resources"), dict) else {},
            "research_done": list(v.get("research_done") or []) if isinstance(v, dict) and isinstance(v.get("research_done"), list) else [],
            "storage_bonus": float(v.get("storage_bonus") or 0.0) if isinstance(v, dict) else 0.0,
        },
        "production_context": production_context,
        # UI: hero, gear, items, salvage
        "hero": hero_summary,
        "magic": magic_ui,
        "crafting": crafting_ui,
        "recommendations": recommendations,
        "inventory": inventory_summary,
        "items_fungible": {str(k): int(fungible.get(k) or 0) for k in sorted(fungible.keys(), key=lambda x: str(x))},
        "keys_owned": keys_owned,
        "dungeon_keys": dungeon_keys,
        "dungeon_key_tier_gating": _dungeon_key_tier_gating,
        "unitgear_owned": unitgear_owned,
        "gear_by_role": gear_by_role,
        "salvage_shards": shards,
        "gear_combat": gear_combat_summary,
        "squad_gear": squad_gear_summary,
        "gear_crafting": gear_crafting_summary,
        "salvage_suggestion": salvage_suggestion,
        "craft_suggestion": craft_suggestion,
        "active_expeditions": active_expeditions,
        "research_active": research_active,
        "research_queue": research_queue,
        "research_surface": research_surface,
        "alliance": {
            "tag": alliance_tag,
            "name": alliance_name,
            "role": alliance_role,
            "members_count": alliance_members_count,
        } if alliance_tag else None,
        "queues": queues,
        "troops": troops,
        # Unit training economy (cost per unit, flat batch duration) so Train
        # buttons can show honest cost/time — projection of unit_economy SSOT.
        "unit_economy": _unit_economy_projection(),
        # Net-food truth for the resource bar: mirrors the tick's P35.1 sink.
        "troop_upkeep": _troop_upkeep_projection(troops, params, wd=wd, world=world),
        # KROK 94: Villager pool backend truth
        "villager_pool": _get_villager_pool(wd, village_id) if village_id else None,
        "reports_recent": reports_recent,
        "events_recent": events_recent,
        # Latest rejected command for THIS player (never silently drop a failed action).
        "last_rejected": last_rejected,
        # Unified truthful activity feed (completed/failed outcomes), newest first.
        "player_feed": player_feed,
        # Server-decided economy bottlenecks + recommended building ("why build next").
        "economy_pressure": economy_pressure,
        # Unified decision-oriented player state (phase/goal/actions/results/warnings).
        "player_flow": player_flow,
        # Cliffhangers, daily loop, session-end hooks (read-only).
        "retention_surface": retention_surface,
        "social_surface": social_surface,
        "content_arc": content_arc,
        "midgame_surface": midgame_surface,
        "mafia_surface": mafia_surface,
        "alliance_season_surface": alliance_season_surface,
        "governance_surface": governance_surface,
        # Server-ranked, fog-safe target deck (raid/scout cards with exact action payloads).
        "target_deck": target_deck,
        # Active real-condition quest objective + progress + reward + next preview.
        "quest_rail": quest_rail,
        "questline_id": questline_id,
        # Is the world advancing? (mode/tick/last_tick_error; client flags a frozen world).
        "world_progress": world_progress,
        # Map-facing derived objects (READ-ONLY)
        "travels": travels,
        # Persistent threat signal (same truth /api/game/threat serves) so the defense beat is
        # visible on the village view BEFORE a strike schedules — not only during its warning window.
        # `incoming`/eta come from the retaliation projection already in travels (no second log scan).
        # Same object handed to build_player_flow above, so status.threat and player_flow agree.
        "threat": threat_block,
        # Phase 1 legibility (owner strengthen 2026-07-30): projection of
        # what the NEXT ignored strike will cost — strike count, band-picked
        # buildings + siphon %, prep hints. Reads the same JSON config the
        # damage module reads, so the forecast and the actual damage can
        # never disagree. Client renders the chip on the incoming-threat
        # rail row; `null` when the module is disabled or config missing.
        "retaliation_forecast": _build_retaliation_forecast_or_none(
            world=world, player_id=str(player_id), repo_root=Path(__file__).resolve().parents[2],
        ),
        "sieges": sieges_view,
        "pvp": pvp,
        "villages_all": villages_all,
        "vertical_slice": vs_cfg,
        "villagers_cfg": villagers_cfg,
        # KROK 78: Weekly stats for UI
        # KROK 91: Weekly badges
        # KROK 133: Weekly badge thresholds (single source of truth)
        "stats": {
            "weekly": stats_weekly,
            "weekly_badges": weekly_badges,
            "weekly_thresholds": weekly_thresholds
        },
        # Phase C3 progression chips — small read-only surfaces the top HUD uses
        # to answer "what's my ambition arc right now" without another endpoint.
        # Kept minimal on purpose; the client can already read village.buildings,
        # hero.level / xp, and inventory rarity itself.
        "progression": _progression_summary(wd, player_id=str(player_id), hero_summary=hero_summary),
    }
