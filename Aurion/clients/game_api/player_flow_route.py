"""GET /api/game/player_flow route handler (kept OUT of service.py per its size contract).

Returns the unified, decision-oriented player state (game/mvp/player_flow_v1, exposed by
read_status_summary as status.player_flow). READ-ONLY: no disk writes, no tick, no network, no
wall-clock, no random — deterministic from the workdir JSON truth.

Failure modes:
  400 missing_player_id   — no player_id (and no verified Telegram identity)
  403 <guard>             — Telegram guard rejected the player
  404 player_not_found    — player_id not registered in players.json
  409 world_not_ready     — world.json missing
  500 player_flow_failed  — status projection raised
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List


def handle_player_flow(handler: Any, query: Dict[str, List[str]]) -> None:
    from game.mvp.status_cli import read_status_summary

    player_id = (query.get("player_id") or [""])[0]
    if not player_id:
        uid = None
        try:
            uid = handler._get_verified_tg_user_id()
        except (OSError, ValueError, TypeError) as e:
            _ = e
        if uid is not None:
            from clients.game_api.service import player_id_from_telegram_user
            player_id = player_id_from_telegram_user(int(uid))
        else:
            handler._send_json(400, {"error": "missing_player_id"})
            return

    guard = handler._tg_guard_player(str(player_id))
    if guard:
        handler._send_json(403, {"error": guard})
        return

    workdir = handler._get_workdir()
    if not os.path.exists(os.path.join(workdir, "world.json")):
        handler._send_json(409, {"error": "world_not_ready"})
        return

    pdoc: Dict[str, Any] = {}
    try:
        with open(os.path.join(workdir, "players.json"), encoding="utf-8") as f:
            pdoc = json.load(f)
    except (OSError, ValueError) as e:
        _ = e
    players = (pdoc.get("players") or {}) if isinstance(pdoc, dict) else {}
    if str(player_id) not in players:
        handler._send_json(404, {"error": "player_not_found"})
        return

    try:
        s = read_status_summary(workdir, player_id=str(player_id))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        handler._send_json(500, {"error": "player_flow_failed", "detail": str(e)})
        return

    pf = s.get("player_flow") if isinstance(s.get("player_flow"), dict) else {}
    try:
        from clients.game_api.ui_labels import enrich_flow_payload
        village = (s.get("village") or {}) if isinstance(s.get("village"), dict) else {}
        buildings = village.get("buildings") if isinstance(village.get("buildings"), dict) else {}
        resources = village.get("resources") if isinstance(village.get("resources"), dict) else {}
        pf = enrich_flow_payload(
            pf,
            village=village,
            buildings=buildings,
            resources=resources,
            player={"id": str(player_id), "faction_id": s.get("faction_id")},
            world_rules={},
            world=s.get("world") if isinstance(s.get("world"), dict) else {},
            world_config=(s.get("production_context") or {}).get("world_config")
            if isinstance(s.get("production_context"), dict)
            else {},
            ruleset_params=(s.get("production_context") or {}).get("ruleset_params")
            if isinstance(s.get("production_context"), dict)
            else {},
        )
    except (ImportError, TypeError, ValueError, KeyError) as e:
        _ = e
    handler._send_json(200, pf)
