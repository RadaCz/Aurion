"""Building projection layer — runtime-truthful "next upgrade + why" for each
real building the player can upgrade.

Wraps action_preview_v1.preview_build() for every upgradeable building in a
village and returns a dict the UI can consume directly. No fictional unlocks —
only effects that exist in the engine today.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from game.mvp.action_preview_v1 import preview_build
from game.mvp.economy_costs import build_cost

PROJECTABLE_BUILDINGS: List[str] = [
    "hq", "warehouse", "granary", "barracks", "wall",
    "market", "workshop", "forge",
    "lumberyard", "clay_pit", "iron_mine", "crop_field",
]


def compute_building_projections(
    village: Dict[str, Any],
    player: Optional[Dict[str, Any]] = None,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
    get_tile: Optional[Callable[[int, int], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    v = village if isinstance(village, dict) else {}
    buildings = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
    projections: Dict[str, Any] = {}

    for bid in PROJECTABLE_BUILDINGS:
        current_level = int(buildings.get(bid, 0) or 0)
        next_level = current_level + 1

        preview = preview_build(
            v, player, world,
            building=bid,
            target_level=next_level,
            get_tile=get_tile,
            world_config=world_config,
            ruleset_params=ruleset_params,
        )

        projections[bid] = {
            "current_level": current_level,
            "next_level": next_level,
            "cost": preview.get("cost", {}),
            "duration_ticks": preview.get("duration_ticks", 0),
            "effect": preview.get("effect", {}),
            "hint_key": preview.get("next_hint_key", ""),
            "hint_params": preview.get("next_hint_params", {}),
        }

    return projections
