"""GET /api/game/mafia — extracted from service.py (Phase G)."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import parse_qs


def handle_mafia_get(handler: Any, path: str, query_str: str) -> bool:
    """Handle GET /api/game/mafia. Returns True if handled."""
    if path != "/api/game/mafia":
        return False

    from clients.game_api.service_layers.ops_policy import vs_is_hidden

    if vs_is_hidden(Path(handler._get_workdir()), "mafia"):
        handler._send_json(403, {"error": "disabled_by_vertical_slice", "surface": "mafia"})
        return True

    q = parse_qs(query_str)
    player_id = (q.get("player_id") or [""])[0]
    if not player_id:
        try:
            uid = handler._get_verified_tg_user_id()
        except (OSError, UnicodeDecodeError, ValueError):
            uid = None
        if uid is not None:
            from clients.game_api.service import player_id_from_telegram_user

            player_id = player_id_from_telegram_user(int(uid))
        else:
            handler._send_json(400, {"error": "missing_player_id"})
            return True

    guard = handler._tg_guard_player(str(player_id))
    if guard:
        handler._send_json(403, {"error": guard})
        return True

    try:
        world = handler._load_world()
        ops = world.get("mafia_ops") if isinstance(world, dict) else []
        if not isinstance(ops, list):
            ops = []
        tick = int(world.get("tick") or 0) if isinstance(world, dict) else 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        handler._send_json(500, {"error": "mafia_failed", "detail": str(e)})
        print("[OPS_WARN] game_api mafia_read_route exception", str(e))
        return True

    handler._send_json(
        200,
        {"schema": "mafia_ops_v0", "player_id": str(player_id), "tick": int(tick), "ops": ops},
    )
    return True
