"""v699 — truthful action previews (cost/duration/effect) from SSOT engines."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable, Dict, Optional

from game.mvp.economy_costs import build_cost, build_duration_ticks
from game.mvp.production_engine import compute_village_production_snapshot
from game.mvp.unit_economy import unit_train_cost, unit_train_duration

_PROD_BUMP: Dict[str, str] = {
    "lumberyard": "lumberyard",
    "clay_pit": "clay_pit",
    "iron_mine": "iron_mine",
    "crop_field": "crop_field",
    "farm": "crop_field",
}

_RES_FOR_BUILDING: Dict[str, str] = {
    "lumberyard": "wood",
    "clay_pit": "clay",
    "iron_mine": "iron",
    "crop_field": "food",
    "farm": "food",
}


def _default_get_tile(_x: int, _y: int) -> Dict[str, Any]:
    return {}


def _preview_ctx(
    village: Dict[str, Any],
    player: Optional[Dict[str, Any]],
    world: Optional[Dict[str, Any]],
    world_config: Optional[Dict[str, Any]],
    ruleset_params: Optional[Dict[str, Any]],
    get_tile: Optional[Callable[[int, int], Dict[str, Any]]],
) -> tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any], Callable[[int, int], Dict[str, Any]]]:
    v = village if isinstance(village, dict) else {}
    p = player if isinstance(player, dict) else {}
    w = world if isinstance(world, dict) else {}
    wc = world_config if isinstance(world_config, dict) else {}
    rp = ruleset_params if isinstance(ruleset_params, dict) else {}
    gt = get_tile or _default_get_tile
    return v, p, w, wc, rp, gt


def _prod_snapshot(
    village: Dict[str, Any],
    player: Dict[str, Any],
    *,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
    get_tile: Optional[Callable[[int, int], Dict[str, Any]]] = None,
) -> Dict[str, int]:
    v, p, w, wc, rp, gt = _preview_ctx(village, player, world, world_config, ruleset_params, get_tile)
    snap = compute_village_production_snapshot(
        v, p, world=w, world_config=wc, get_tile=gt, ruleset_params=rp,
    )
    pt = snap.get("per_tick") if isinstance(snap.get("per_tick"), dict) else {}
    return {k: int(pt.get(k) or 0) for k in ("wood", "clay", "iron", "food")}


def _cap_snapshot(
    village: Dict[str, Any],
    player: Dict[str, Any],
    *,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
    get_tile: Optional[Callable[[int, int], Dict[str, Any]]] = None,
) -> Dict[str, int]:
    v, p, w, wc, rp, gt = _preview_ctx(village, player, world, world_config, ruleset_params, get_tile)
    snap = compute_village_production_snapshot(
        v, p, world=w, world_config=wc, get_tile=gt, ruleset_params=rp,
    )
    caps = snap.get("caps") if isinstance(snap.get("caps"), dict) else {}
    return {k: int(caps.get(k) or 0) for k in ("wood", "clay", "iron", "food")}


def preview_build(
    village: Dict[str, Any],
    player: Optional[Dict[str, Any]],
    world_rules: Optional[Dict[str, Any]],
    *,
    building: str,
    target_level: int,
    get_tile: Optional[Callable[[int, int], Dict[str, Any]]] = None,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    bkey = str(building or "")
    lv = max(1, int(target_level))
    cost = dict(build_cost(bkey, lv))
    duration = int(build_duration_ticks(lv))
    out: Dict[str, Any] = {"cost": cost, "duration_ticks": duration, "effect": {}}

    v = village if isinstance(village, dict) else {}
    p = player if isinstance(player, dict) else {}
    wr = world_rules if isinstance(world_rules, dict) else {}
    w = world if isinstance(world, dict) else wr

    bump = _PROD_BUMP.get(bkey)
    if bump:
        before = _prod_snapshot(
            v, p, world=w, world_config=world_config, ruleset_params=ruleset_params, get_tile=get_tile,
        )
        after_v = deepcopy(v)
        blds = dict(after_v.get("buildings") or {})
        blds[bkey] = lv
        if bkey == "farm" and int(blds.get("crop_field") or 0) < lv:
            blds["crop_field"] = lv
        after_v["buildings"] = blds
        after = _prod_snapshot(
            after_v, p, world=w, world_config=world_config, ruleset_params=ruleset_params, get_tile=get_tile,
        )
        res = _RES_FOR_BUILDING.get(bkey, "food")
        delta = int(after.get(res, 0) - before.get(res, 0))
        if delta > 0:
            out["effect"] = {"production_delta": {res: delta}}
            out["next_hint_key"] = "preview.hint.production_delta"
            out["next_hint_params"] = {"n": delta, "res": res}
    elif bkey == "warehouse":
        before = _cap_snapshot(
            v, p, world=w, world_config=world_config, ruleset_params=ruleset_params, get_tile=get_tile,
        )
        after_v = deepcopy(v)
        blds = dict(after_v.get("buildings") or {})
        blds["warehouse"] = lv
        after_v["buildings"] = blds
        after = _cap_snapshot(
            after_v, p, world=w, world_config=world_config, ruleset_params=ruleset_params, get_tile=get_tile,
        )
        delta = int(after.get("wood", 0) - before.get("wood", 0))
        if delta > 0:
            out["effect"] = {"capacity_delta": {"storage": delta}}
            out["next_hint_key"] = "preview.hint.capacity_delta"
            out["next_hint_params"] = {"n": delta}
    elif bkey == "granary":
        # 2026-07-13 CEO delegation: granary has a real engine effect
        # (production_engine.compute_production caps food at 900 + granary_lvl x 500)
        # but the projection layer had no branch — the UI showed no
        # "next upgrade + why" for granary. Mirror the warehouse pattern:
        # cap snapshot before/after → food delta.
        before = _cap_snapshot(
            v, p, world=w, world_config=world_config, ruleset_params=ruleset_params, get_tile=get_tile,
        )
        after_v = deepcopy(v)
        blds = dict(after_v.get("buildings") or {})
        blds["granary"] = lv
        after_v["buildings"] = blds
        after = _cap_snapshot(
            after_v, p, world=w, world_config=world_config, ruleset_params=ruleset_params, get_tile=get_tile,
        )
        delta = int(after.get("food", 0) - before.get("food", 0))
        if delta > 0:
            out["effect"] = {"capacity_delta": {"food": delta}}
            out["next_hint_key"] = "preview.hint.capacity_delta"
            out["next_hint_params"] = {"n": delta, "res": "food"}
    elif bkey == "barracks":
        out["effect"] = {"unlock": "militia_training"}
        out["next_hint_key"] = "preview.hint.unlock_militia"
        out["next_hint_params"] = {}
    elif bkey in ("market", "market_hall"):
        out["effect"] = {"unlock": "market_trade"}
        out["next_hint_key"] = "preview.hint.unlock_market"
        out["next_hint_params"] = {}
    else:
        out["next_hint_key"] = "preview.hint.build_generic"
        out["next_hint_params"] = {}

    return out


def preview_train(
    village: Optional[Dict[str, Any]],
    *,
    unit: str,
    amount: int = 1,
    train_speed_mult: float = 1.0,
) -> Dict[str, Any]:
    _ = village
    u = str(unit or "militia")
    n = max(1, int(amount))
    cost = unit_train_cost(u, amount=n)
    duration = unit_train_duration(u, amount=n, train_speed_mult=train_speed_mult)
    return {
        "cost": cost,
        "duration_ticks": duration,
        "effect": {"train_delta": {u: n}},
        "next_hint_key": "preview.hint.train_delta",
        "next_hint_params": {"n": n, "unit": u},
    }
