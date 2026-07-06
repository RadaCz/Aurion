"""GET /api/game/ui/home — compact first-viewport projection (read-only)."""

from __future__ import annotations

from typing import Any, Dict, List

from clients.game_api.ui_labels import enrich_flow_action, enrich_status_labels, enrich_ui_target


def build_ui_home(status: Dict[str, Any]) -> Dict[str, Any]:
    """Project existing status truth into a Travian-like home viewport payload."""
    v = status.get("village") if isinstance(status.get("village"), dict) else {}
    eff = v.get("building_effects") if isinstance(v.get("building_effects"), dict) else {}
    pf = status.get("player_flow") if isinstance(status.get("player_flow"), dict) else {}
    acts = pf.get("available_actions") if isinstance(pf.get("available_actions"), list) else []
    primary = next((a for a in acts if isinstance(a, dict) and a.get("enabled") is not False), acts[0] if acts else None)

    hud = {
        "tick": status.get("tick"),
        "has_village": bool(status.get("has_village") or status.get("village_id") or v.get("exists")),
        "village_id": status.get("village_id") or v.get("id"),
        "resources": v.get("resources") if isinstance(v.get("resources"), dict) else {},
        "production_per_tick": eff.get("estimated_base_production_per_tick") if isinstance(eff.get("estimated_base_production_per_tick"), dict) else {},
        "resource_cap": eff.get("resource_cap"),
    }

    blds = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
    village_scene = {
        "exists": hud["has_village"],
        "buildings": blds,
        "field_ids": ["lumberyard", "clay_pit", "iron_mine", "crop_field", "farm"],
        "center_ids": ["hq", "warehouse", "barracks", "wall", "workshop"],
        "build_queue_len": len(((status.get("queues") or {}).get("build") or [])) if isinstance(status.get("queues"), dict) else 0,
    }

    queues: List[Dict[str, Any]] = []
    qdoc = status.get("queues") if isinstance(status.get("queues"), dict) else {}
    for it in (qdoc.get("build") or [])[:5]:
        if isinstance(it, dict):
            queues.append({"kind": "build", "building": it.get("building_id") or it.get("building"), "ready_tick": it.get("ready_tick") or it.get("finish_tick")})

    movements: List[Dict[str, Any]] = []
    for it in (status.get("travels") or status.get("movements") or status.get("active_movements") or [])[:8]:
        if isinstance(it, dict):
            movements.append(it)

    incoming: List[Dict[str, Any]] = []
    rs = status.get("retention_surface") if isinstance(status.get("retention_surface"), dict) else {}
    cliff = rs.get("primary_cliffhanger") if isinstance(rs.get("primary_cliffhanger"), dict) else None
    if cliff and cliff.get("headline"):
        incoming.append({"kind": "cliffhanger", "headline": cliff.get("headline"), "detail": cliff.get("detail")})
    for q in queues:
        incoming.append({"kind": "queue", **q})
    lr = status.get("last_rejected") if isinstance(status.get("last_rejected"), dict) else None
    if lr and lr.get("reason"):
        incoming.append({"kind": "rejection", "command_type": lr.get("command_type"), "reason": lr.get("reason")})

    opportunities: List[Dict[str, Any]] = []
    deck = status.get("target_deck") if isinstance(status.get("target_deck"), list) else []
    for t in deck[:3]:
        if isinstance(t, dict):
            opportunities.append(enrich_ui_target({
                "headline": (t.get("headline") or t.get("label")),
                "tile": t.get("tile"),
                "action_kind": t.get("action_kind"),
                "risk": t.get("risk"),
            }))
    qr = pf.get("quest_rail") if isinstance(pf.get("quest_rail"), dict) else {}
    if qr.get("label") and not qr.get("all_complete"):
        opportunities.append({"kind": "quest", "label": qr.get("label"), "label_key": qr.get("label_key"),
                              "progress": qr.get("progress"), "reward": qr.get("reward")})

    primary_enriched = None
    if isinstance(primary, dict):
        primary_enriched = enrich_flow_action(dict(primary), buildings=blds)

    attention = {
        "now": {
            "label": (primary_enriched or {}).get("label") if isinstance(primary_enriched, dict) else None,
            "label_key": (primary_enriched or {}).get("label_key") if isinstance(primary_enriched, dict) else None,
            "label_params": (primary_enriched or {}).get("label_params") if isinstance(primary_enriched, dict) else None,
            "action": primary_enriched,
            "goal": pf.get("current_goal"),
        },
        "incoming": incoming[:6],
        "opportunities": opportunities[:5],
    }

    feed = status.get("player_feed") if isinstance(status.get("player_feed"), list) else []
    last_outcome = feed[0] if feed and isinstance(feed[0], dict) else (status.get("last_action_report") if isinstance(status.get("last_action_report"), dict) else {})

    return {
        "schema": "ui_home_v1",
        "hud": hud,
        "village_scene": village_scene,
        "queues": queues,
        "movements": movements,
        "attention": attention,
        "last_outcome": last_outcome,
    }


def handle_ui_home(handler: Any, query: Dict[str, List[str]]) -> None:
    from game.mvp.status_cli import read_status_summary

    player_id = (query.get("player_id") or [""])[0]
    if not player_id:
        uid = None
        try:
            uid = handler._get_verified_tg_user_id()
        except (OSError, ValueError, TypeError):
            uid = None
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
    try:
        status = read_status_summary(workdir, player_id=str(player_id))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        handler._send_json(500, {"error": "ui_home_failed", "detail": str(e)})
        return

    try:
        status = enrich_status_labels(status)
    except (ImportError, TypeError, ValueError, KeyError):
        pass
    handler._send_json(200, build_ui_home(status))
