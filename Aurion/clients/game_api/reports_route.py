"""GET /api/game/reports/* routes — extracted from service.py to keep the monolith off its size cap."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import parse_qs


def handle_reports_get(handler: Any, path: str, u: Any) -> bool:
    """Handle reports read routes. Returns True if path was handled."""
    from clients.game_api.service import (
        _apply_npc_reward_if_needed,
        list_reports_for_player,
        ops_warn,
        player_id_from_telegram_user,
    )

    if path == "/api/game/reports/explain":
        # Belief-grade explain endpoint.
        # Accept either ?report_id=... (legacy) or ?event_id=... (belief tests).
        # Parse query locally to avoid any upstream "shared qs" wiring mistakes.
        qs = parse_qs(u.query or "")
        report_id = (qs.get("report_id") or [""])[0].strip()
        event_id = (qs.get("event_id") or [""])[0].strip()

        if (not report_id) and event_id:
            # Convention: combat explain files are stored as combat_<event_id>.json
            report_id = f"combat_{event_id}"

        if not report_id:
            handler._send_json(400, {"error": "missing_report_id", "reason_code": "missing_report_id"})
            return True

        wd = Path(handler._get_workdir())
        expl_path = wd / "ops" / "replay_explain" / f"{report_id}.json"
        if not expl_path.exists() and report_id.endswith('.json'):
            expl_path = wd / "ops" / "replay_explain" / report_id

        if not expl_path.exists():
            handler._send_json(404, {"error": "explain_not_found", "reason_code": "explain_not_found", "report_id": report_id})
            return True

        try:
            obj = json.loads(expl_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            handler._send_json(500, {"error": "explain_read_failed", "reason_code": "explain_read_failed", "details": str(e)})
            return True

        if isinstance(obj, dict):
            obj.setdefault("report_id", report_id)
            if event_id:
                obj.setdefault("event_id", event_id)

        handler._send_json(200, obj)
        return True

    if path == "/api/game/reports/recent":
        q = parse_qs(u.query)
        limit = int((q.get("limit") or ["20"])[0])
        limit = max(1, min(200, limit))
        try:
            wd = Path(handler._get_workdir())
            reports_dir = wd / "reports"
            items: List[Dict[str, Any]] = []
            if reports_dir.exists() and reports_dir.is_dir():
                # List all JSON files deterministically (sorted by filename)
                files = sorted(reports_dir.glob("*.json"))
                # Battle/threat reports are named "battle_*"/"threat_*", which sort lexicographically
                # BEFORE the many per-tick "production_*"/"spawn_*" reports — so a plain filename tail
                # silently drops every combat result (from the feed AND from win crediting below).
                # Union the relevant reports with the general tail so battles are never excluded; the
                # items list is sorted by tick and capped to `limit` afterwards, so display stays bounded.
                tail = files[-limit * 2:] if len(files) > limit * 2 else files
                # battle_ covers both PvP battles and dungeon raid reports
                # (dungeon_raid.py writes battle_<id>.json with kind=dungeon).
                relevant = [p for p in files if p.name.startswith(("battle_", "threat_"))]
                candidates = sorted(set(tail) | set(relevant))
                for p in candidates:
                    try:
                        r = json.loads(p.read_text(encoding="utf-8"))
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        # Explicit error handling: skip invalid file
                        _ = e  # Acknowledge exception
                        continue
                    if not isinstance(r, dict):
                        continue
                    # Include compact report metadata for UI (battle + threat).
                    schema = str(r.get("schema") or "")
                    kind = str(r.get("kind") or "")
                    event_id = r.get("event_id")

                    # Credit NPC wins (npc_tier1_wins -> quest reward) + apply camp cooldown/refill
                    # idempotently when a battle report surfaces through the recent-reports feed —
                    # the path the play client actually polls. The battle resolves in the tick; this
                    # is the natural-loop hook that turns a win into quest progress + a refreshed camp.
                    # apply_npc_reward_if_needed is keyed by report id, so repeat calls are no-ops.
                    if schema == "battle_report_v1" and event_id:
                        r = _apply_npc_reward_if_needed(handler._get_workdir(), r)

                    if (schema == "battle_report_v1" or (kind == "combat" and event_id)) and event_id:
                        tick = int(r.get("tick") or r.get("resolve_tick") or 0)
                        winner = str(r.get("winner") or "?")
                        from_v = str(r.get("from") or "?")
                        to_v = str(r.get("to") or "?")
                        explain_ref = r.get("explain_ref")
                        items.append({
                            "schema": "battle_report_v1",
                            "kind": "battle",
                            "id": str(p.name),
                            "event_id": str(event_id),
                            "tick": tick,
                            "winner": winner,
                            "from": from_v,
                            "to": to_v,
                            "explain_ref": str(explain_ref) if explain_ref else None,
                            "file": p.name,
                        })
                    elif schema == "report_v0" and kind == "dungeon":
                        # CONTRACT art.7 (audit finding 2): dungeon raid reports
                        # were invisible to this endpoint (schema report_v0 fell
                        # through). Project them so the outcome of a run is
                        # listable wherever recent reports surface.
                        tick = int(r.get("tick") or 0)
                        items.append({
                            "schema": "report_v0",
                            "kind": "dungeon",
                            "id": str(p.name),
                            "event_id": str(event_id or ""),
                            "tick": tick,
                            "winner": str(r.get("winner") or "?"),
                            "attacker_id": str(r.get("attacker_id") or ""),
                            "dungeon_room": int(r.get("dungeon_room") or 0),
                            "dungeon_tier": int(r.get("dungeon_tier") or 0),
                            "x": int(r.get("x") or 0),
                            "y": int(r.get("y") or 0),
                            "replay_ref": str(r.get("replay_ref") or "") or None,
                            "file": p.name,
                        })
                    elif schema == "threat_report_v1":
                        tick = int(r.get("tick") or 0)
                        pid = str(r.get("player_id") or "")
                        title = str(r.get("title") or "")
                        threat_v = int(r.get("threat") or 0)
                        new_level = str(r.get("new_level") or "") if r.get("new_level") is not None else ""
                        hs = r.get("hotspot") if isinstance(r.get("hotspot"), dict) else None
                        hotspot = None
                        if isinstance(hs, dict):
                            try:
                                hotspot = {"x": int(hs.get("x") or 0), "y": int(hs.get("y") or 0)}
                            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                                hotspot = None
                        items.append({
                            "schema": "threat_report_v1",
                            "kind": "threat",
                            "id": str(p.name),
                            "tick": tick,
                            "player_id": pid,
                            "title": title,
                            "threat": threat_v,
                            "new_level": new_level,
                            "hotspot": hotspot,
                            "file": p.name,
                        })
            # Sort: newest tick desc, then event_id asc
            items.sort(key=lambda x: (-int(x.get("tick") or 0), str(x.get("event_id") or "")))
            items = items[:limit]
            handler._send_json(200, {"ok": True, "items": items})
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            handler._send_json(500, {"error": "reports_recent_failed", "detail": str(e)})
            print("[OPS_WARN] game_api service swallowed exception", str(e))
        return True

    if path == "/api/game/reports":
        q = parse_qs(u.query)
        player_id = (q.get("player_id") or [""])[0]
        if not player_id:
            try:
                uid = handler._get_verified_tg_user_id()
            except (OSError, UnicodeDecodeError, ValueError):
                uid = None
            if uid is not None:
                player_id = player_id_from_telegram_user(int(uid))
            else:
                handler._send_json(400, {"error": "missing_player_id"})
                return True
        guard = None if handler._is_internal_local_bot() else handler._tg_guard_player(str(player_id))
        if guard:
            handler._send_json(403, {"error": guard})
            return True
        try:
            items = list_reports_for_player(handler._get_workdir(), player_id=str(player_id))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            handler._send_json(500, {"error": "reports_failed", "detail": str(e)})
            print("[OPS_WARN] game_api service swallowed exception", str(e))
            return True
        handler._send_json(200, {"reports": items})
        return True

    if path.startswith("/api/game/reports/"):
        battle_id = path[len("/api/game/reports/"):]
        battle_id = str(battle_id).strip()
        if battle_id in ("explain", "recent"):
            return False
        if not battle_id:
            handler._send_json(400, {"error": "missing_battle_id"})
            return True

        q = parse_qs(u.query)
        player_id = (q.get("player_id") or [""])[0]
        if not player_id:
            try:
                uid = handler._get_verified_tg_user_id()
            except (OSError, UnicodeDecodeError, ValueError):
                uid = None
            if uid is not None:
                player_id = player_id_from_telegram_user(int(uid))
            else:
                handler._send_json(400, {"error": "missing_player_id"})
                return True
        guard = None if handler._is_internal_local_bot() else handler._tg_guard_player(str(player_id))
        if guard:
            handler._send_json(403, {"error": guard})
            return True

        wd = Path(handler._get_workdir())
        reports_dir = wd / "reports"
        p = reports_dir / f"{battle_id}.json"
        if not p.exists():
            # allow passing with/without .json
            p = reports_dir / battle_id
        if not p.exists():
            # UX: report may be missing (race/GC). Avoid noisy 404.
            handler._send_json(200, {"exists": False, "error": "not_found", "report_id": battle_id})
            return True
        try:
            rep = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            handler._send_json(500, {"error": "read_failed", "detail": str(e)})
            print("[OPS_WARN] game_api service swallowed exception", str(e))
            return True
        rep = _apply_npc_reward_if_needed(handler._get_workdir(), rep)
        # activity: report viewed
        if player_id:
            try:
                from game.mvp.activity import append_event
                rtick = int((rep.get("tick") or rep.get("resolve_tick") or 0))
                append_event(handler._get_workdir(), event_type="report_viewed", tick=rtick, player_id=str(player_id), payload={"report_id": str(battle_id)})
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("battle_report_viewed_event_failed", str(e))
                pass
        handler._send_json(200, rep)
        return True

    return False
