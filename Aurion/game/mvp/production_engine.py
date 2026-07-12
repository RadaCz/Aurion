"""Village production truth engine.

Goals:
- Deterministic, pure computation from state -> production snapshot.
- Single authority: tick runner must apply production only via apply_production().

This module intentionally operates on plain dict state to match the rest of MVP.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from math import floor
from math import isfinite
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple, Union


class ProductionContractError(RuntimeError):
    """Raised when production inputs violate the production contract."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _safe_int(x: Any, default: int = 0) -> int:
    try:
        return int(x)
    except (TypeError, ValueError):
        return int(default)


def _finite_float(x: Any, *, default: float) -> float:
    """Parse a float and enforce finiteness."""

    try:
        v = float(x)
    except (TypeError, ValueError):
        v = float(default)
    if not isfinite(v):
        raise ProductionContractError("production_bad_multiplier")
    return v


def _mul_int_floor(value: int, factor: float) -> int:
    # Deterministic integer math: floor after multiplication.
    # factor is expected to be finite; tick_runner validates knobs.
    # The epsilon absorbs binary-float artifacts (100 * 1.15 evaluates to
    # 114.99999999999999) so products that are exact integers in real
    # arithmetic floor to that integer; genuine fractions (e.g. 4.3125)
    # still floor down. Domain values are << 1e6, well inside the safe
    # range for an absolute 1e-9 guard.
    return int(floor(float(value) * float(factor) + 1e-9))


def _clamp(v: int, lo: int, hi: int) -> int:
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


def _get_dict(d: Any) -> Dict[str, Any]:
    if isinstance(d, dict):
        return d
    return {}


def _resource_cap(base: int, building_level: int, cap_step: int, storage_bonus: float) -> int:
    lvl = max(0, _safe_int(building_level, 0))
    bonus = max(0.0, float(storage_bonus))
    # base cap grows linearly with lvl; bonus scales multiplicatively.
    return int(floor((base + (lvl * cap_step)) * (1.0 + bonus)))


def compute_production(
    village: Dict[str, Any],
    player: Dict[str, Any],
    world_rules: Dict[str, Any],
    *,
    get_tile: Callable[[int, int], Dict[str, Any]],
    world_seed: Union[int, str],
    tick_rate: int,
    storage_bonus: float,
    region_bonus_per_owned_tile: int,
    max_region_bonus: int,
    owned_tiles: int,
    faction_bonuses: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Compute production snapshot from state.

    Inputs are treated read-only.
    Returns a dict matching production_snapshot_v1:
      {"schema":"production_snapshot_v1","per_tick":{...},"caps":{...}}

    Notes:
    - This mirrors the existing MVP semantics: tile base resources are sampled,
      then building multipliers, research bonuses, perks, faction and world
      multipliers are applied in a fixed order.
    - Any invalid negative intermediate is a contract violation.
    """

    v = village
    b = _get_dict(v.get("buildings"))

    # Tile base resources.
    # If village provides an explicit tile_resources snapshot, prefer it.
    # This is critical for deterministic tests and for worlds that pre-bake tiles.
    tr = v.get("tile_resources") if isinstance(v.get("tile_resources"), dict) else None
    if isinstance(tr, dict):
        base_wood = _safe_int(tr.get("wood"), 0)
        base_clay = _safe_int(tr.get("clay"), 0)
        base_iron = _safe_int(tr.get("iron"), 0)
        base_food = _safe_int(tr.get("food"), 0)
    else:
        x = _safe_int(v.get("x"), 0)
        y = _safe_int(v.get("y"), 0)
        tile = get_tile(x, y) or {}
        tile_res = _get_dict(tile.get("resources"))
        base_wood = _safe_int(tile_res.get("wood"), 0)
        base_clay = _safe_int(tile_res.get("clay"), 0)
        base_iron = _safe_int(tile_res.get("iron"), 0)
        base_food = _safe_int(tile_res.get("food"), 0)

    if base_wood < 0 or base_clay < 0 or base_iron < 0 or base_food < 0:
        raise ProductionContractError("production_negative")

    # Building multipliers.
    wood_mul = 1.0 + (0.15 * max(0, _safe_int(b.get("lumberyard"), 0)))
    clay_mul = 1.0 + (0.15 * max(0, _safe_int(b.get("clay_pit"), 0)))
    iron_mul = 1.0 + (0.15 * max(0, _safe_int(b.get("iron_mine"), 0)))
    food_mul = 1.0 + (0.15 * max(0, _safe_int(b.get("crop_field"), 0)))

    # Research bonuses (default 1.0).
    research_done = v.get("research_done")
    if not isinstance(research_done, list):
        research_done = []
    research_set = {str(x) for x in research_done if isinstance(x, str)}
    if "industry_1" in research_set:
        wood_mul *= 1.10
        clay_mul *= 1.10
        iron_mul *= 1.10
    if "industry_2" in research_set:
        wood_mul *= 1.08
        clay_mul *= 1.08
        iron_mul *= 1.08
    if "farming_1" in research_set:
        food_mul *= 1.10
    if "farming_2" in research_set:
        food_mul *= 1.08

    # Hero perks.
    hero = _get_dict(player.get("hero"))
    perks = _get_dict(hero.get("perks"))
    prod_perk = max(0, _safe_int(perks.get("production"), 0))
    # deterministic: +2% per point
    perk_mul = 1.0 + (0.02 * prod_perk)
    wood_mul *= perk_mul
    clay_mul *= perk_mul
    iron_mul *= perk_mul
    food_mul *= perk_mul

    # Faction bonuses (optional).
    if faction_bonuses:
        wood_mul *= float(faction_bonuses.get("wood", 1.0))
        clay_mul *= float(faction_bonuses.get("clay", 1.0))
        iron_mul *= float(faction_bonuses.get("iron", 1.0))
        food_mul *= float(faction_bonuses.get("food", 1.0))

    # World multiplier.
    world_prod_mul = float(_get_dict(world_rules).get("production_multiplier", 1.0))
    if world_prod_mul < 0:
        raise ProductionContractError("production_negative")
    wood_mul *= world_prod_mul
    clay_mul *= world_prod_mul
    iron_mul *= world_prod_mul
    food_mul *= world_prod_mul

    # Convert into per-tick ints: apply the tick rate BEFORE the single final
    # floor (variant A, owner-approved 2026-07-12) — flooring base*mult first
    # erased every tile with base <= 3 once villager allocation (25%) entered
    # the multiplier chain. Whole-number products are unchanged.
    rate = max(0, int(tick_rate))
    add_wood = _mul_int_floor(base_wood * rate, wood_mul)
    add_clay = _mul_int_floor(base_clay * rate, clay_mul)
    add_iron = _mul_int_floor(base_iron * rate, iron_mul)
    add_food = _mul_int_floor(base_food * rate, food_mul)

    # Region control / owned-tiles bonus (deterministic clamp).
    if owned_tiles > 0 and region_bonus_per_owned_tile > 0:
        bonus = int(owned_tiles) * int(region_bonus_per_owned_tile)
        bonus = _clamp(bonus, 0, int(max_region_bonus))
        add_wood += bonus
        add_clay += bonus
        add_iron += bonus

    if add_wood < 0 or add_clay < 0 or add_iron < 0 or add_food < 0:
        raise ProductionContractError("production_negative")

    # Caps. wood/clay/iron keep their original fixed formula untouched (out
    # of scope here; changing the base shifted golden-baseline output).
    # Food's per-level step is now 500 (Village Depth Wave 1, owner-approved
    # variant A, 2026-07-12) replacing the old 200/level step, which was
    # previously gated behind buildings_d_enabled (effectively dead in
    # practice); decoupled from that flag. The base (900) is unchanged so a
    # granary=0 village produces byte-identical caps to before.
    warehouse_lvl = max(0, _safe_int(b.get("warehouse"), 0))
    granary_lvl = max(0, _safe_int(b.get("granary"), 0))
    cap_wood = _resource_cap(1200, warehouse_lvl, 250, storage_bonus)
    cap_clay = _resource_cap(1200, warehouse_lvl, 250, storage_bonus)
    cap_iron = _resource_cap(1200, warehouse_lvl, 250, storage_bonus)
    cap_food = _resource_cap(900, granary_lvl, 500, storage_bonus)

    # Contract: caps non-negative.
    if cap_wood < 0 or cap_clay < 0 or cap_iron < 0 or cap_food < 0:
        raise ProductionContractError("production_negative")

    return {
        "schema": "production_snapshot_v1",
        "per_tick": {"wood": int(add_wood), "clay": int(add_clay), "iron": int(add_iron), "food": int(add_food)},
        "caps": {"wood": int(cap_wood), "clay": int(cap_clay), "iron": int(cap_iron), "food": int(cap_food)},
    }


def compute_production_breakdown(
    village: Dict[str, Any],
    player: Dict[str, Any],
    world_rules: Dict[str, Any],
    *,
    get_tile: Callable[[int, int], Dict[str, Any]],
    world_seed: Union[int, str],
    tick_rate: int,
    storage_bonus: float,
    region_bonus_per_owned_tile: int,
    max_region_bonus: int,
    owned_tiles: int,
    faction_bonuses: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Build a deterministic explanation of production.

    Breakdown is computed by re-running compute_production() on neutralized
    variants, measuring sequential deltas in a stable order.

    Invariant (by construction):
      base_per_tick + sum(mod.delta_per_tick) == final per_tick
    """

    # Validate finiteness of knob-like floats (for breakdown surface discipline).
    _ = _finite_float(storage_bonus, default=0.0)

    v0: Dict[str, Any] = dict(village)
    p0: Dict[str, Any] = dict(player)
    w0: Dict[str, Any] = dict(world_rules) if isinstance(world_rules, dict) else {}

    def _variant(
        *,
        bld: Dict[str, Any],
        research: list[str],
        perk_points: int,
        world_mul: float,
        faction: Optional[Dict[str, float]],
        owned_tiles_v: int,
    ) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
        vv = dict(v0)
        vv["buildings"] = dict(bld)
        vv["research_done"] = list(research)

        pp = dict(p0)
        hero = _get_dict(pp.get("hero"))
        perks = dict(_get_dict(hero.get("perks")))
        perks["production"] = int(max(0, int(perk_points)))
        hero["perks"] = perks
        pp["hero"] = hero

        ww = dict(w0)
        ww["production_multiplier"] = _finite_float(world_mul, default=1.0)

        # owned_tiles is passed separately to compute_production; keep here for signature symmetry.
        _ = int(owned_tiles_v)
        return vv, pp, ww

    # Normalize buildings and inputs.
    b_all = _get_dict(v0.get("buildings"))
    b_norm: Dict[str, Any] = {}
    for bk in sorted([k for k in b_all.keys() if isinstance(k, str)]):
        b_norm[bk] = max(0, _safe_int(b_all.get(bk), 0))

    research_done = v0.get("research_done")
    if not isinstance(research_done, list):
        research_done = []
    research_keys = sorted({str(x) for x in research_done if isinstance(x, str)})

    hero = _get_dict(p0.get("hero"))
    perks = _get_dict(hero.get("perks"))
    prod_perk = max(0, _safe_int(perks.get("production"), 0))

    world_mul = _finite_float(_get_dict(w0).get("production_multiplier", 1.0), default=1.0)
    tr = int(max(0, int(tick_rate)))

    # Deterministic mod list.
    mod_specs: list[Tuple[str, str]] = []
    for bk in ("crop_field", "clay_pit", "iron_mine", "lumberyard"):
        if int(b_norm.get(bk, 0) or 0) > 0:
            mod_specs.append(("building", bk))
    for rk in ("farming_1", "farming_2", "industry_1", "industry_2"):
        if rk in research_keys:
            mod_specs.append(("research", rk))
    if prod_perk > 0:
        mod_specs.append(("perk", "production"))
    if faction_bonuses:
        mod_specs.append(("faction", "faction"))
    if world_mul != 1.0:
        mod_specs.append(("world", "production_multiplier"))
    if tr != 1:
        mod_specs.append(("world", "tick_rate"))
    if owned_tiles > 0 and region_bonus_per_owned_tile > 0 and max_region_bonus > 0:
        mod_specs.append(("world", "region_bonus"))
    mod_specs = sorted(mod_specs, key=lambda t: (t[0], t[1]))

    # Baseline: zero production buildings, no research/perks/faction, world_mul=1.
    b0: Dict[str, Any] = dict(b_norm)
    for k in ("lumberyard", "clay_pit", "iron_mine", "crop_field"):
        b0[k] = 0
    v_base, p_base, w_base = _variant(bld=b0, research=[], perk_points=0, world_mul=1.0, faction=None, owned_tiles_v=0)
    snap_base = compute_production(
        v_base,
        p_base,
        w_base,
        get_tile=get_tile,
        world_seed=world_seed,
        tick_rate=int(tr),
        storage_bonus=float(storage_bonus),
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
        faction_bonuses=None,
    )
    base_pt = _get_dict(snap_base.get("per_tick"))
    base_per_tick = {k: int(_safe_int(base_pt.get(k), 0)) for k in ("wood", "clay", "iron", "food")}

    # Accumulator.
    cur_per_tick = dict(base_per_tick)
    acc_b = dict(b0)
    acc_research: list[str] = []
    acc_perk = 0
    acc_faction: Optional[Dict[str, float]] = None
    acc_world_mul = 1.0
    acc_owned_tiles = 0

    def _compute_current() -> Dict[str, int]:
        vv, pp, ww = _variant(
            bld=acc_b,
            research=acc_research,
            perk_points=acc_perk,
            world_mul=acc_world_mul,
            faction=acc_faction,
            owned_tiles_v=acc_owned_tiles,
        )
        snap = compute_production(
            vv,
            pp,
            ww,
            get_tile=get_tile,
            world_seed=world_seed,
            tick_rate=int(tr),
            storage_bonus=float(storage_bonus),
            region_bonus_per_owned_tile=int(region_bonus_per_owned_tile) if acc_owned_tiles > 0 else 0,
            max_region_bonus=int(max_region_bonus) if acc_owned_tiles > 0 else 0,
            owned_tiles=int(acc_owned_tiles),
            faction_bonuses=acc_faction,
        )
        pt = _get_dict(snap.get("per_tick"))
        return {k: int(_safe_int(pt.get(k), 0)) for k in ("wood", "clay", "iron", "food")}

    mods_out: list[Dict[str, Any]] = []

    for kind, key in mod_specs:
        if kind == "building":
            acc_b[key] = int(b_norm.get(key, 0) or 0)
            nxt = _compute_current()
            delta = {k: int(nxt[k] - cur_per_tick[k]) for k in ("wood", "clay", "iron", "food")}
            mods_out.append({"kind": "building", "key": str(key), "delta_per_tick": dict(delta)})
            cur_per_tick = nxt
            continue
        if kind == "research":
            if key not in acc_research:
                acc_research.append(key)
            acc_research = sorted(acc_research)
            nxt = _compute_current()
            delta = {k: int(nxt[k] - cur_per_tick[k]) for k in ("wood", "clay", "iron", "food")}
            m = {"wood": 1.0, "clay": 1.0, "iron": 1.0, "food": 1.0}
            if key == "industry_1":
                m["wood"] = 1.10
                m["clay"] = 1.10
                m["iron"] = 1.10
            elif key == "industry_2":
                m["wood"] = 1.08
                m["clay"] = 1.08
                m["iron"] = 1.08
            elif key == "farming_1":
                m["food"] = 1.10
            elif key == "farming_2":
                m["food"] = 1.08
            mods_out.append(
                {
                    "kind": "research",
                    "key": str(key),
                    "multiplier": {k: float(_finite_float(m[k], default=1.0)) for k in ("wood", "clay", "iron", "food")},
                    "delta_per_tick": dict(delta),
                }
            )
            cur_per_tick = nxt
            continue
        if kind == "perk":
            acc_perk = int(prod_perk)
            nxt = _compute_current()
            delta = {k: int(nxt[k] - cur_per_tick[k]) for k in ("wood", "clay", "iron", "food")}
            mul = 1.0 + (0.02 * float(prod_perk))
            mods_out.append(
                {
                    "kind": "perk",
                    "key": "production",
                    "multiplier": {k: float(_finite_float(mul, default=1.0)) for k in ("wood", "clay", "iron", "food")},
                    "delta_per_tick": dict(delta),
                }
            )
            cur_per_tick = nxt
            continue
        if kind == "faction":
            acc_faction = dict(faction_bonuses) if faction_bonuses else None
            if acc_faction is not None:
                for rk in ("wood", "clay", "iron", "food"):
                    acc_faction[rk] = float(_finite_float(acc_faction.get(rk, 1.0), default=1.0))
            nxt = _compute_current()
            delta = {k: int(nxt[k] - cur_per_tick[k]) for k in ("wood", "clay", "iron", "food")}
            mult = {k: float(_finite_float((acc_faction or {}).get(k, 1.0), default=1.0)) for k in ("wood", "clay", "iron", "food")}
            mods_out.append({"kind": "faction", "key": "faction", "multiplier": dict(mult), "delta_per_tick": dict(delta)})
            cur_per_tick = nxt
            continue
        if kind == "world" and key == "production_multiplier":
            acc_world_mul = float(world_mul)
            nxt = _compute_current()
            delta = {k: int(nxt[k] - cur_per_tick[k]) for k in ("wood", "clay", "iron", "food")}
            mods_out.append(
                {
                    "kind": "world",
                    "key": "production_multiplier",
                    "multiplier": {k: float(_finite_float(acc_world_mul, default=1.0)) for k in ("wood", "clay", "iron", "food")},
                    "delta_per_tick": dict(delta),
                }
            )
            cur_per_tick = nxt
            continue
        if kind == "world" and key == "tick_rate":
            mods_out.append(
                {
                    "kind": "world",
                    "key": "tick_rate",
                    "multiplier": {k: float(_finite_float(float(tr), default=1.0)) for k in ("wood", "clay", "iron", "food")},
                    "delta_per_tick": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
                }
            )
            continue
        if kind == "world" and key == "region_bonus":
            acc_owned_tiles = int(owned_tiles)
            nxt = _compute_current()
            delta = {k: int(nxt[k] - cur_per_tick[k]) for k in ("wood", "clay", "iron", "food")}
            mods_out.append({"kind": "world", "key": "region_bonus", "delta_per_tick": dict(delta)})
            cur_per_tick = nxt
            continue

    # Verify invariant against the real final snapshot.
    sum_pt = dict(base_per_tick)
    for m in mods_out:
        dpt = _get_dict(m.get("delta_per_tick"))
        for k in ("wood", "clay", "iron", "food"):
            sum_pt[k] = int(sum_pt.get(k, 0)) + int(_safe_int(dpt.get(k), 0))

    snap_final = compute_production(
        v0,
        p0,
        w0,
        get_tile=get_tile,
        world_seed=world_seed,
        tick_rate=int(tr),
        storage_bonus=float(storage_bonus),
        region_bonus_per_owned_tile=int(region_bonus_per_owned_tile),
        max_region_bonus=int(max_region_bonus),
        owned_tiles=int(owned_tiles),
        faction_bonuses=faction_bonuses,
    )
    pt_final = _get_dict(snap_final.get("per_tick"))
    final_pt = {k: int(_safe_int(pt_final.get(k), 0)) for k in ("wood", "clay", "iron", "food")}
    if sum_pt != final_pt:
        raise ProductionContractError("production_breakdown_mismatch")

    return {"base_per_tick": dict(base_per_tick), "mods": list(mods_out)}


def apply_production(village: Dict[str, Any], snapshot: Dict[str, Any], tick_delta: int) -> None:
    """Apply production snapshot into village resources.

    Side-effects: only mutates village["resources"].
    """

    delta = max(0, int(tick_delta))
    per_tick = _get_dict(snapshot.get("per_tick"))
    caps = _get_dict(snapshot.get("caps"))

    res = _get_dict(village.get("resources"))
    # Ensure keys exist.
    for k in ("wood", "clay", "iron", "food"):
        if k not in res:
            res[k] = 0

    for k in ("wood", "clay", "iron", "food"):
        add = _safe_int(per_tick.get(k), 0) * delta
        cap = _safe_int(caps.get(k), 0)
        cur = _safe_int(res.get(k), 0)
        if cur < 0 or add < 0 or cap < 0:
            raise ProductionContractError("production_negative")
        res[k] = _clamp(cur + add, 0, cap)

    village["resources"] = res


def _load_factions_doc() -> Dict[str, Any]:
    try:
        repo_root = Path(__file__).resolve().parents[2]
        raw = (repo_root / "game" / "config" / "factions_v1.json").read_text(encoding="utf-8")
        doc = json.loads(raw)
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return {}


def compute_production_resource_mult(
    village: Dict[str, Any],
    player: Dict[str, Any],
    *,
    world_config: Optional[Dict[str, Any]] = None,
    factions_doc: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    """Read-only per-resource multipliers (villagers, faction, building D). Matches tick_runner."""
    mult = {"wood": 1.0, "clay": 1.0, "iron": 1.0, "food": 1.0}
    b = _get_dict(village.get("buildings"))
    cfg2 = world_config if isinstance(world_config, dict) else {}
    vcfg = (cfg2.get("villagers") or {}) if isinstance(cfg2, dict) else {}
    if bool(vcfg.get("enabled")):
        vstate = village.get("villagers") if isinstance(village.get("villagers"), dict) else {}
        alloc_milli = vstate.get("alloc_milli") if isinstance(vstate.get("alloc_milli"), dict) else {}
        try:
            aw = int(alloc_milli.get("wood", 0) or 0)
            ac = int(alloc_milli.get("clay", 0) or 0)
            ai = int(alloc_milli.get("iron", 0) or 0)
            af = int(alloc_milli.get("food", 0) or 0)
        except (TypeError, ValueError):
            aw, ac, ai, af = 250, 250, 250, 250
        if int(aw + ac + ai + af) != 1000:
            aw, ac, ai, af = 250, 250, 250, 250
        total = max(1, int(vstate.get("total", 10) or 0))
        extra = max(0, total - 10)
        wf_milli = min(3000, 1000 + extra * 20)
        wf = float(wf_milli) / 1000.0
        mult["wood"] *= wf * (float(aw) / 1000.0)
        mult["clay"] *= wf * (float(ac) / 1000.0)
        mult["iron"] *= wf * (float(ai) / 1000.0)
        mult["food"] *= wf * (float(af) / 1000.0)

    fdoc = factions_doc if isinstance(factions_doc, dict) else _load_factions_doc()
    factions = (fdoc.get("factions") or {}) if isinstance(fdoc, dict) else {}
    pf = str(player.get("faction_id") or "")
    fdef = factions.get(pf) if isinstance(factions, dict) else None
    if isinstance(fdef, dict):
        pb = fdef.get("production_bonus_milli") if isinstance(fdef.get("production_bonus_milli"), dict) else {}
        for rk in ("wood", "clay", "iron", "food"):
            try:
                bm = int(pb.get(rk) or 0)
            except (TypeError, ValueError):
                bm = 0
            mult[rk] *= (1000.0 + float(bm)) / 1000.0

    params = ruleset_params if isinstance(ruleset_params, dict) else {}
    if bool(params.get("buildings_d_enabled")):
        smelter_lvl = int(b.get("smelter", 0) or 0)
        tannery_lvl = int(b.get("tannery", 0) or 0)
        if smelter_lvl < 0 or tannery_lvl < 0:
            raise ProductionContractError("production_bad_multiplier")
        iron_milli = min(500, int(smelter_lvl) * 100)
        food_milli = min(500, int(tannery_lvl) * 100)
        mult["iron"] *= (1000.0 + float(iron_milli)) / 1000.0
        mult["food"] *= (1000.0 + float(food_milli)) / 1000.0

    for rk in ("wood", "clay", "iron", "food"):
        mv = float(mult.get(rk, 1.0))
        if (not math.isfinite(mv)) or mv < 0:
            raise ProductionContractError("production_bad_multiplier")
    return mult


def compute_village_production_snapshot(
    village: Dict[str, Any],
    player: Dict[str, Any],
    *,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    get_tile: Callable[[int, int], Dict[str, Any]],
    factions_doc: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
    storage_bonus: Optional[float] = None,
    region_bonus_per_owned_tile: int = 0,
    max_region_bonus: int = 0,
    owned_tiles: int = 0,
) -> Dict[str, Any]:
    """SSOT village production snapshot — shared by tick_runner and UI preview."""
    w = world if isinstance(world, dict) else {}
    params = ruleset_params if isinstance(ruleset_params, dict) else {}
    if not params and isinstance(w.get("params"), dict):
        params = dict(w.get("params") or {})

    try:
        tick_rate = int(params.get("resource_rate_per_tick") or w.get("resource_rate_per_tick") or 0)
    except (TypeError, ValueError):
        tick_rate = 0
    if tick_rate < 0:
        raise ProductionContractError("production_negative")

    try:
        world_prod_mul = float(params.get("production_multiplier") or w.get("production_multiplier") or 1.0)
    except (TypeError, ValueError):
        world_prod_mul = 1.0
    if (not math.isfinite(world_prod_mul)) or world_prod_mul < 0:
        raise ProductionContractError("production_bad_multiplier")

    world_seed = w.get("seed") if w.get("seed") is not None else w.get("world_seed")
    if world_seed is None:
        world_seed = 1

    sb = float(village.get("storage_bonus") or 0.0) if storage_bonus is None else float(storage_bonus)
    mult = compute_production_resource_mult(
        village,
        player,
        world_config=world_config,
        factions_doc=factions_doc,
        ruleset_params=params,
    )
    return compute_production(
        village,
        player,
        {"production_multiplier": world_prod_mul},
        get_tile=get_tile,
        world_seed=world_seed,
        tick_rate=int(tick_rate),
        storage_bonus=float(sb),
        region_bonus_per_owned_tile=int(region_bonus_per_owned_tile),
        max_region_bonus=int(max_region_bonus),
        owned_tiles=int(owned_tiles),
        faction_bonuses=mult,
    )
