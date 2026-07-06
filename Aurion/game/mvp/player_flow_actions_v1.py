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
    if cost:
        for k, need in cost.items():
            have = int(res.get(k) or 0)
            if have < int(need or 0):
                return f"málo {k} ({have}/{need})"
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
        if out.get("enabled") is not False:
            out["enabled"] = False
    return out
