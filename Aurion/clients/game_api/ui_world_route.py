"""GET /api/game/ui/world — compact map viewport projection (read-only)."""

from __future__ import annotations

from typing import Any, Dict, List

from clients.game_api.ui_labels import enrich_status_labels, enrich_ui_target


def build_ui_world(status: Dict[str, Any]) -> Dict[str, Any]:
    """Project status truth into a Travian-like world/map payload."""
    tick = int(status.get("tick") or 0)
    travels: List[Dict[str, Any]] = []
    for it in (status.get("travels") or [])[:12]:
        if isinstance(it, dict):
            travels.append(it)

    sieges: List[Dict[str, Any]] = []
    for it in (status.get("sieges") or status.get("sieges_view") or [])[:6]:
        if isinstance(it, dict):
            sieges.append(it)

    deck = status.get("target_deck") if isinstance(status.get("target_deck"), list) else []
    targets: List[Dict[str, Any]] = []
    for t in deck[:5]:
        if isinstance(t, dict):
            targets.append(enrich_ui_target({
                "headline": t.get("headline") or t.get("label"),
                "tile": t.get("tile"),
                "action_kind": t.get("action_kind"),
                "action": t.get("action"),
                "risk": t.get("risk"),
                "stakes": t.get("stakes"),
                "recommended_troops": t.get("recommended_troops"),
                "poi_category": t.get("poi_category"),
                "decision_type": t.get("decision_type"),
                "target_flavor": t.get("target_flavor"),
                "known": t.get("known"),
            }))

    mg = status.get("map_guidance") if isinstance(status.get("map_guidance"), dict) else {}
    guide = mg.get("recommended_target") if isinstance(mg.get("recommended_target"), dict) else None

    threats: List[Dict[str, Any]] = []
    feed = status.get("player_feed") if isinstance(status.get("player_feed"), list) else []
    for it in feed[:8]:
        if not isinstance(it, dict):
            continue
        if str(it.get("kind") or "").lower() in ("threat", "threat_report", "incoming_raid"):
            threats.append(it)
    reports = status.get("reports_recent") if isinstance(status.get("reports_recent"), list) else []
    for r in reports:
        if not isinstance(r, dict):
            continue
        if r.get("kind") == "threat" or str(r.get("schema") or "") == "threat_report_v1":
            threats.append(r)
    threats = threats[:4]

    v = status.get("village") if isinstance(status.get("village"), dict) else {}
    center = None
    if isinstance(v.get("x"), (int, float)) and isinstance(v.get("y"), (int, float)):
        center = {"x": int(v["x"]), "y": int(v["y"])}

    return {
        "schema": "ui_world_v1",
        "tick": tick,
        "center": center,
        "travels": travels,
        "sieges": sieges,
        "targets": targets,
        "recommended_target": guide,
        "threats": threats,
    }


def handle_ui_world(handler: Any, query: Dict[str, List[str]]) -> None:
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
        handler._send_json(500, {"error": "ui_world_failed", "detail": str(e)})
        return

    try:
        status = enrich_status_labels(status)
    except (ImportError, TypeError, ValueError, KeyError):
        pass
    handler._send_json(200, build_ui_world(status))
