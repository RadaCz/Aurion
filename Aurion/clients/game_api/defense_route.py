"""Read-only, player-scoped GET /api/game/defense (C8.1 R8).

Returns the pre-attack defense decision for the player's incoming NPC retaliation. Every number is a
thin projection of SERVER truth: the retaliation event queue (``load_pending`` — events.jsonl is the
authority) and the real game economy (``defense_projection`` -> action_preview + economy_costs +
unit_economy + defense_rules). The route computes no client-facing rules of its own and never mutates
persisted state.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs


def handle_defense_get(handler: Any, path: str, query: str) -> bool:
    """Return True iff this route handled the request. Mounted from service._GameAPIHandler.do_GET."""
    if path != "/api/game/defense":
        return False

    q = parse_qs(query or "")
    player_id = str((q.get("player_id") or [""])[0]).strip()
    if not player_id:
        handler._send_json(400, {"error": "missing_player_id"})
        return True

    # Player/session scoping, same guard the other private game reads use: a verified Telegram/session
    # identity must match the requested player_id (no-op in no-auth dev mode).
    guard = handler._tg_guard_player(player_id)
    if guard:
        handler._send_json(403, {"error": guard})
        return True
    # And the player must actually belong to THIS world/session — a foreign/ghost id is forbidden even
    # in dev mode, so the endpoint never leaks another player's incoming-strike projection.
    try:
        players = handler._load_json("players.json", {"schema": "players_v0", "players": {}})
        known = (players.get("players") or {}) if isinstance(players, dict) else {}
    except (OSError, ValueError, TypeError, KeyError):
        known = {}
    if str(player_id) not in known:
        handler._send_json(403, {"error": "unknown_player"})
        return True

    try:
        from game.mvp.threat_retaliation_v1 import load_pending, defense_projection
        workdir = handler._get_workdir()
        world = handler._load_world()
        world = world if isinstance(world, dict) else {}
        villages = handler._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
        villages = villages if isinstance(villages, dict) else {"villages": {}}
        tick = int(handler._current_tick())
        # Event-queue authority: reconcile the in-memory world mirror from events.jsonl. reconcile=True
        # mutates only the loaded copy (the route never writes world.json back), so this stays read-only.
        load_pending(workdir, world, tick, reconcile=True)
        proj = defense_projection(world, villages, player_id, tick, workdir=workdir)
    except (ImportError, OSError, ValueError, TypeError, KeyError) as e:
        handler._send_json(500, {"error": "defense_projection_failed", "detail": str(e)[:200]})
        return True

    if not proj:
        from game.mvp.threat_retaliation_v1 import defense_lifecycle_outcome
        lifecycle = defense_lifecycle_outcome(workdir, world, player_id, tick)
        handler._send_json(200, {
            "schema": "defense_decision_v2", "player_id": player_id, "incoming": False,
            "retaliation_id": lifecycle.get("retaliation_id"),
            "recommended_action": "none", "reason_key": "defense.reco.no_incoming",
            "lifecycle": lifecycle,
        })
        return True

    out = {"player_id": player_id, "incoming": True}
    out.update(proj)
    handler._send_json(200, out)
    return True
