"""Dominance v1 (global player score).

Purpose
  - Deterministic, cross-loop score to drive season dominance.
  - Disabled by default via world.params.dominance_enabled.

Truth
  - world.stats.dominance_points_by_player: {player_id:int}
  - world.stats.dominance_sources_total: {source_key:int}

Sources (v1)
  - market_volume_units: + (volume_units // 100)
  - expedition_clear_tierN: + (tier * 10)
  - war_battle_win: + 5

Notes
  - This module never reads wall-clock time.
  - All updates are monotonic increments.
"""

from __future__ import annotations

from typing import Any, Dict, Optional


def _get_stats(world: Dict[str, Any]) -> Dict[str, Any]:
    stats = world.get("stats")
    if not isinstance(stats, dict):
        stats = {}
        world["stats"] = stats
    return stats


def _get_map_int(stats: Dict[str, Any], key: str) -> Dict[str, int]:
    m = stats.get(key)
    if not isinstance(m, dict):
        m = {}
        stats[key] = m
    out: Dict[str, int] = {}
    for k, v in m.items():
        out[str(k)] = int(v or 0)
    # write back normalized
    stats[key] = {k: int(v) for k, v in sorted(out.items())}
    return out


def _bump_map(stats: Dict[str, Any], key: str, subkey: str, delta: int) -> None:
    if int(delta) == 0:
        return
    m = _get_map_int(stats, key)
    m[str(subkey)] = int(m.get(str(subkey), 0) or 0) + int(delta)
    stats[key] = {k: int(v) for k, v in sorted(m.items())}


def _bump_counter(stats: Dict[str, Any], key: str, delta: int) -> None:
    if int(delta) == 0:
        return
    stats[key] = int(stats.get(key, 0) or 0) + int(delta)


def is_enabled(world: Dict[str, Any]) -> bool:
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    return bool(params.get("dominance_enabled") is True)


def record_market_trade(world: Dict[str, Any], *, buyer_id: str, seller_id: str, volume_units: int) -> None:
    """Award dominance points for trade volume (v1).

    Points are granted to both buyer and seller to encourage liquidity.
    """
    if not is_enabled(world):
        return
    vol = int(volume_units or 0)
    if vol <= 0:
        return
    pts = int(vol // 100)
    if pts <= 0:
        return
    stats = _get_stats(world)
    _bump_map(stats, "dominance_points_by_player", str(buyer_id), pts)
    _bump_map(stats, "dominance_points_by_player", str(seller_id), pts)
    _bump_counter(stats, "dominance_points_total", pts * 2)
    _bump_map(stats, "dominance_sources_total", "market_volume_units", pts * 2)


def record_expedition_clear(world: Dict[str, Any], *, player_id: str, tier: int) -> None:
    if not is_enabled(world):
        return
    t = int(tier or 0)
    if t <= 0:
        return
    pts = int(t * 10)
    stats = _get_stats(world)
    _bump_map(stats, "dominance_points_by_player", str(player_id), pts)
    _bump_counter(stats, "dominance_points_total", pts)
    _bump_map(stats, "dominance_sources_total", f"expedition_clear_tier{t}", pts)


def record_war_battle_win(world: Dict[str, Any], *, winner_id: Optional[str]) -> None:
    if not is_enabled(world):
        return
    if not winner_id:
        return
    pts = 5
    stats = _get_stats(world)
    _bump_map(stats, "dominance_points_by_player", str(winner_id), pts)
    _bump_counter(stats, "dominance_points_total", pts)
    _bump_map(stats, "dominance_sources_total", "war_battle_win", pts)



def record_tile_capture(world: Dict[str, Any], *, player_id: str) -> None:
    """Award dominance points for successful tile capture.

    Governed by world.params.dominance_enabled. Points value can be overridden via
    world.params.dominance_capture_tile_points (int).
    """
    if not is_enabled(world):
        return
    pid = str(player_id or "")
    if not pid:
        return
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    raw_pts = params.get("dominance_capture_tile_points")
    if isinstance(raw_pts, bool):
        pts = 20
    elif isinstance(raw_pts, int):
        pts = int(raw_pts)
    elif isinstance(raw_pts, str) and raw_pts.strip().isdigit():
        pts = int(raw_pts.strip())
    else:
        pts = 20
    if pts <= 0:
        return
    stats = _get_stats(world)
    _bump_map(stats, "dominance_points_by_player", pid, pts)
    _bump_counter(stats, "dominance_points_total", pts)
    _bump_map(stats, "dominance_sources_total", "tile_capture", pts)

