"""v699 — project cost/duration/effect/disabled_reason/next_hint_key onto player_flow actions."""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from game.mvp.action_preview_v1 import preview_build, preview_train


def _preview_for_action(
    action: Dict[str, Any],
    *,
    village: Optional[Dict[str, Any]] = None,
    player: Optional[Dict[str, Any]] = None,
    world_rules: Optional[Dict[str, Any]] = None,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
    buildings: Optional[Dict[str, Any]] = None,
    get_tile: Optional[Callable[[int, int], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    if not isinstance(action, dict):
        return {}
    aid = str(action.get("id") or "")
    blds = buildings if isinstance(buildings, dict) else {}
    v = village if isinstance(village, dict) else {"buildings": blds}
    if isinstance(village, dict) and isinstance(buildings, dict) and "buildings" not in v:
        v = dict(v)
        v["buildings"] = blds
    wr = world_rules if isinstance(world_rules, dict) else {}
    w = world if isinstance(world, dict) else wr
    if aid.startswith("build_"):
        building = aid[6:]
        lv = int(blds.get(building) or 0) + 1
        return preview_build(
            v,
            player,
            wr,
            building=building,
            target_level=lv,
            get_tile=get_tile,
            world=w,
            world_config=world_config,
            ruleset_params=ruleset_params,
        )
    if aid.startswith("train_") or "/quick/train" in str(action.get("api") or ""):
        q = action.get("query") if isinstance(action.get("query"), dict) else {}
        unit = str(q.get("unit") or "militia")
        n = int(q.get("n") or 1)
        return preview_train(v, unit=unit, amount=n)
    return {}


def build_action_cost(
    action: Dict[str, Any],
    *,
    village: Optional[Dict[str, Any]] = None,
    player: Optional[Dict[str, Any]] = None,
    world_rules: Optional[Dict[str, Any]] = None,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
    buildings: Optional[Dict[str, Any]] = None,
    get_tile: Optional[Callable[[int, int], Dict[str, Any]]] = None,
) -> Dict[str, int]:
    prev = _preview_for_action(
        action,
        village=village,
        player=player,
        world_rules=world_rules,
        world=world,
        world_config=world_config,
        ruleset_params=ruleset_params,
        buildings=buildings,
        get_tile=get_tile,
    )
    cost = prev.get("cost") if isinstance(prev.get("cost"), dict) else {}
    return {k: int(v) for k, v in cost.items() if int(v or 0) > 0}


def build_action_duration(
    action: Dict[str, Any],
    *,
    village: Optional[Dict[str, Any]] = None,
    player: Optional[Dict[str, Any]] = None,
    world_rules: Optional[Dict[str, Any]] = None,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
    buildings: Optional[Dict[str, Any]] = None,
    get_tile: Optional[Callable[[int, int], Dict[str, Any]]] = None,
) -> int:
    prev = _preview_for_action(
        action,
        village=village,
        player=player,
        world_rules=world_rules,
        world=world,
        world_config=world_config,
        ruleset_params=ruleset_params,
        buildings=buildings,
        get_tile=get_tile,
    )
    return int(prev.get("duration_ticks") or 0)


def build_action_effect(
    action: Dict[str, Any],
    *,
    village: Optional[Dict[str, Any]] = None,
    player: Optional[Dict[str, Any]] = None,
    world_rules: Optional[Dict[str, Any]] = None,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
    buildings: Optional[Dict[str, Any]] = None,
    get_tile: Optional[Callable[[int, int], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    prev = _preview_for_action(
        action,
        village=village,
        player=player,
        world_rules=world_rules,
        world=world,
        world_config=world_config,
        ruleset_params=ruleset_params,
        buildings=buildings,
        get_tile=get_tile,
    )
    eff = prev.get("effect") if isinstance(prev.get("effect"), dict) else {}
    return dict(eff)


def disabled_reason(
    action: Dict[str, Any],
    *,
    resources: Optional[Dict[str, Any]] = None,
    buildings: Optional[Dict[str, Any]] = None,
    village: Optional[Dict[str, Any]] = None,
    player: Optional[Dict[str, Any]] = None,
    world_rules: Optional[Dict[str, Any]] = None,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
    get_tile: Optional[Callable[[int, int], Dict[str, Any]]] = None,
) -> Optional[str]:
    if not isinstance(action, dict):
        return None
    if action.get("enabled") is False:
        return str(action.get("reason") or action.get("disabled_reason") or "")
    res = resources if isinstance(resources, dict) else {}
    cost = action.get("cost") if isinstance(action.get("cost"), dict) else build_action_cost(
        action,
        village=village,
        player=player,
        world_rules=world_rules,
        world=world,
        world_config=world_config,
        ruleset_params=ruleset_params,
        buildings=buildings,
        get_tile=get_tile,
    )
    ru = _first_unaffordable(cost, res)
    if ru:
        k, have, need = ru
        # English is SSOT — the client localizes via disabled_reason_key (set in enrich_action_economy);
        # this string is the fallback for key-unaware renderers. Never a Czech literal (#32 EN leak).
        return f"Not enough {k} ({have}/{need})"
    return None


def _first_unaffordable(
    cost: Optional[Dict[str, Any]], res: Optional[Dict[str, Any]]
) -> Optional[tuple]:
    """(resource_key, have, need) for the first cost item the player cannot afford, else None."""
    if not isinstance(cost, dict):
        return None
    r = res if isinstance(res, dict) else {}
    for k, need in cost.items():
        have = int(r.get(k) or 0)
        need_i = int(need or 0)
        if have < need_i:
            return (str(k), have, need_i)
    return None


def enrich_action_economy(
    action: Dict[str, Any],
    *,
    buildings: Optional[Dict[str, Any]] = None,
    resources: Optional[Dict[str, Any]] = None,
    village: Optional[Dict[str, Any]] = None,
    player: Optional[Dict[str, Any]] = None,
    world_rules: Optional[Dict[str, Any]] = None,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
    get_tile: Optional[Callable[[int, int], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    if not isinstance(action, dict):
        return action
    out = dict(action)
    prev = _preview_for_action(
        out,
        village=village,
        player=player,
        world_rules=world_rules,
        world=world,
        world_config=world_config,
        ruleset_params=ruleset_params,
        buildings=buildings,
        get_tile=get_tile,
    )
    cost = prev.get("cost") if isinstance(prev.get("cost"), dict) else {}
    if cost:
        out["cost"] = {k: int(v) for k, v in cost.items()}
    dur = int(prev.get("duration_ticks") or 0)
    if dur:
        out["duration_ticks"] = dur
    effect = prev.get("effect") if isinstance(prev.get("effect"), dict) else {}
    if effect:
        out["effect"] = effect
    if prev.get("next_hint_key"):
        out["next_hint_key"] = str(prev.get("next_hint_key"))
        params = prev.get("next_hint_params") if isinstance(prev.get("next_hint_params"), dict) else {}
        if params:
            out["next_hint_params"] = params
    dr = disabled_reason(
        out,
        resources=resources,
        buildings=buildings,
        village=village,
        player=player,
        world_rules=world_rules,
        world=world,
        world_config=world_config,
        ruleset_params=ruleset_params,
        get_tile=get_tile,
    )
    if dr:
        out["disabled_reason"] = dr
        # Structured i18n: the client resolves disabled_reason_key per locale (EN "Not enough" /
        # CS "Málo"); disabled_reason stays as the English-SSOT fallback. Only the affordability
        # reason is keyed here — other (upstream) reasons pass through unchanged.
        ru = _first_unaffordable(out.get("cost"), resources)
        if ru:
            k, have, need = ru
            out["disabled_reason_key"] = "flow.reason.insufficient_resource"
            out["disabled_reason_params"] = {"res": k, "have": have, "need": need}
        if out.get("enabled") is not False:
            out["enabled"] = False
    return out
