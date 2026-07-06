"""General POI occupancy guard — blocks player tile claims on resolver POI tiles."""

from __future__ import annotations

from typing import Optional

from game.world.map_poi_resolver_v1 import PoiResolverContext

REJECT_REASON = "tile_has_persisted_poi"


def tile_blocks_player_occupancy(ctx: PoiResolverContext, x: int, y: int) -> bool:
    poi = ctx.resolve_at(int(x), int(y))
    if not isinstance(poi, dict):
        return False
    return bool(poi)


def occupancy_reject_reason(ctx: PoiResolverContext, x: int, y: int) -> Optional[str]:
    if tile_blocks_player_occupancy(ctx, x, y):
        return REJECT_REASON
    return None


def check_new_tile_occupancy(ctx: PoiResolverContext, x: int, y: int) -> Optional[str]:
    """Reject commands that would newly occupy a persisted POI tile."""
    return occupancy_reject_reason(ctx, x, y)
