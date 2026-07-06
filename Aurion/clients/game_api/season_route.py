"""GET season routes — extracted from service.py."""

from __future__ import annotations

from typing import Any


def handle_season_get(handler: Any, path: str) -> bool:
    if path == "/api/game/season/objectives":
        try:
            from game.mvp.season_objectives_v1 import compute_season_objectives

            res = compute_season_objectives(handler._get_workdir())
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            handler._send_json(500, {"error": "season_objectives_failed", "detail": str(e)})
            print("[OPS_WARN] game_api service swallowed exception", str(e))
            return True

        if not isinstance(res, dict):
            handler._send_json(500, {"error": "season_objectives_failed", "detail": "invalid_result"})
            return True

        handler._send_json(200, res)
        return True

    if path != "/api/game/season":
        return False

    world = handler._load_world()
    season = (world.get("season") or {}) if isinstance(world, dict) else {}
    tick = int((world.get("tick") or 0) if isinstance(world, dict) else 0)
    sid = (season.get("season_id") if isinstance(season, dict) else None)
    start_tick = int((season.get("start_tick") or 0) if isinstance(season, dict) else 0)
    length = int((season.get("length_ticks") or 0) if isinstance(season, dict) else 0)
    end_tick = int(start_tick + length) if length > 0 else int(start_tick)
    ticks_left = max(0, int(end_tick) - int(tick))
    lb = handler._load_json("leaderboard.json", {"schema": "leaderboard_v0", "items": []})
    items = (lb.get("items") or []) if isinstance(lb, dict) else []
    top10 = []
    if isinstance(items, list):
        try:
            items2 = [x for x in items if isinstance(x, dict)]
            items2.sort(key=lambda r: int(r.get("score") or 0), reverse=True)
            top10 = items2[:10]
        except (OSError, UnicodeDecodeError, ValueError):
            top10 = []
    elif isinstance(lb, dict) and isinstance(lb.get("top_players"), list):
        top10 = lb.get("top_players")[:10]

    out = {
        "schema": "season_v0",
        "season_id": sid,
        "tick": int(tick),
        "end_tick": int(end_tick),
        "ticks_left": int(ticks_left),
        "frozen": bool(world.get("frozen")) if isinstance(world, dict) else False,
        "freeze_reason": (world.get("freeze_reason") if isinstance(world, dict) else None),
        "freeze_tick": (world.get("freeze_tick") if isinstance(world, dict) else None),
        "top10": top10,
        "season": season if isinstance(season, dict) else {},
    }
    handler._send_json(200, out)
    return True
