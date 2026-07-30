"""Quick-action POST routes (v657) — extracted from service.py to keep the monolith off its size cap.

Handles POST /api/game/quick/{build,train,scout,raid,attack_npc,expedition}. This is a VERBATIM move
of the in-handler logic (only `self.` -> `handler.` + explicit imports), so HTTP status codes, error
paths, the last_action_report behavior, and the autotick ergonomics are byte-for-byte unchanged.
Guarded by tests/test_play_html_command_contracts_v1, test_play_html_golden_loop_v1/v2,
test_combat_loop_depth_v1, test_quick_raid_troops_v1, test_last_action_report_helper_v1.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from game.mvp.status_cli import read_status_summary
from game.client_writer import write_command, WriterError


def handle_quick_post(handler: Any, path: str, u: Any, body: dict) -> None:
    # service-local helpers (late import: service is fully loaded before this route is first used)
    from clients.game_api.service import (
        _get_client_request_id_or_fail, _is_player_admin_locked, _rate_limit,
        _last_action_report_filename, ops_warn, _repo_root,
    )
    q = parse_qs(u.query)
    player_id = handler._resolve_player_id(body)
    if not player_id:
        handler._send_json(400, {"error": "missing_player_id"})
        return
    guard = handler._tg_guard_player(player_id)
    if guard:
        handler._send_json(403, {"error": guard})
        return
    if _is_player_admin_locked(handler._get_workdir(), player_id):
        handler._send_json(403, {"error": "player_locked"})
        return
    rl = _rate_limit(player_id)
    if rl:
        handler._send_json(429, {"error": rl})
        return

    if path == "/api/game/quick/market_accept_npc":
        try:
            client_request_id = _get_client_request_id_or_fail(body)
        except ValueError:
            handler._send_json(400, {"error": "missing_client_request_id"})
            return
        try:
            workdir = str(handler._get_workdir())
            wdoc = handler._load_world()
            seed = int((wdoc.get("seed") or wdoc.get("params", {}).get("seed") or 1) if isinstance(wdoc, dict) else 1)
            from game.mvp.market_npc_offer_v1 import ensure_npc_trader_offer
            from game.mvp.market import accept_offer, MarketError
            oid = ensure_npc_trader_offer(workdir, world_seed=seed)
            result = accept_offer(workdir, player_id=player_id, offer_id=oid, client_tx_id=client_request_id)
            handler._send_json(200, result)
        except MarketError as e:
            handler._send_json(400, {"error": e.code, "detail": e.detail})
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            handler._send_json(500, {"error": "market_accept_npc_failed", "detail": str(e)})
        return

    if path == "/api/game/quick/market_create_suggested":
        try:
            client_request_id = _get_client_request_id_or_fail(body)
        except ValueError:
            handler._send_json(400, {"error": "missing_client_request_id"})
            return
        try:
            st = read_status_summary(handler._get_workdir(), player_id=player_id)
            res = (st.get("village") or {}).get("resources") if isinstance(st.get("village"), dict) else {}
            from game.mvp.market_npc_offer_v1 import suggest_player_create_offer
            from game.mvp.market import create_offer, MarketError
            pair = suggest_player_create_offer(res if isinstance(res, dict) else {})
            if not pair:
                handler._send_json(400, {"error": "insufficient_resources", "detail": "need at least 20 wood"})
                return
            give, get_res = pair
            result = create_offer(str(handler._get_workdir()), player_id=player_id, give=give, get=get_res,
                                  client_tx_id=client_request_id)
            handler._send_json(200, result)
        except MarketError as e:
            handler._send_json(400, {"error": e.code, "detail": e.detail})
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            handler._send_json(500, {"error": "market_create_suggested_failed", "detail": str(e)})
        return

    if path == "/api/game/quick/salvage_suggested":
        try:
            client_request_id = _get_client_request_id_or_fail(body)
        except ValueError:
            handler._send_json(400, {"error": "missing_client_request_id"})
            return
        try:
            workdir = str(handler._get_workdir())
            from game.mvp.salvage_suggestion_v1 import ensure_demo_salvage_item
            sugg = ensure_demo_salvage_item(workdir=workdir, player_id=player_id)
            if not sugg:
                handler._send_json(400, {"error": "no_salvage_target"})
                return
            res = write_command(workdir=workdir, player_id=player_id, command_type="SALVAGE_ITEM",
                                payload={"hero_id": sugg["hero_id"], "item_id": sugg["item_id"]},
                                client_request_id=client_request_id)
            handler._send_json(200, res)
        except WriterError as e:
            handler._send_json(400, {"error": e.code, "detail": str(e)})
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            handler._send_json(500, {"error": "salvage_suggested_failed", "detail": str(e)})
        return

    if path == "/api/game/quick/craft_shard_suggested":
        try:
            client_request_id = _get_client_request_id_or_fail(body)
        except ValueError:
            handler._send_json(400, {"error": "missing_client_request_id"})
            return
        try:
            workdir = str(handler._get_workdir())
            from game.mvp.craft_suggestion_v1 import compute_craft_shard_suggestion
            sugg = compute_craft_shard_suggestion(workdir=workdir, player_id=player_id)
            if not sugg:
                handler._send_json(400, {"error": "no_craft_recipe", "detail": "need rarity shards from salvage first"})
                return
            res = write_command(workdir=workdir, player_id=player_id, command_type="CRAFT_HERO_GEAR_FROM_SHARDS",
                                payload={"hero_id": sugg["hero_id"], "rarity": sugg["rarity"]},
                                client_request_id=client_request_id)
            handler._send_json(200, res)
        except WriterError as e:
            handler._send_json(400, {"error": e.code, "detail": str(e)})
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            handler._send_json(500, {"error": "craft_shard_failed", "detail": str(e)})
        return

    # Fail-closed preflight (v709): set per-branch, invoked inside the write_command
    # try-block so a preflight rejection reuses the WriterError 400 + last_action_report
    # path. Mirrors tick rules only — see clients/game_api/quick_preflight.py.
    run_preflight = None

    if path == "/api/game/quick/build":
        from game.mvp.player_flow_v1 import _quick_build_id
        building = _quick_build_id((q.get("building") or [""])[0] or "farm")
        s = read_status_summary(handler._get_workdir(), player_id=player_id)
        vid = s.get("village_id")
        if not vid:
            handler._send_json(400, {"error": "missing_village"})
            return
        cmd_type = "VILLAGE_BUILD_START"
        payload = {"village_id": vid, "building": building}
        # field_slots_v1: an explicit ring slot makes THIS field the upgrade target.
        raw_slot = (q.get("slot") or [""])[0]
        if str(raw_slot).strip() != "":
            try:
                payload["slot"] = int(raw_slot)
            except (TypeError, ValueError):
                pass
    elif path == "/api/game/quick/train":
        unit = (q.get("unit") or [""])[0] or "militia"
        n = (q.get("n") or [""])[0] or "1"
        try:
            n_int = int(n)
        except (OSError, UnicodeDecodeError, ValueError):
            n_int = 1
        s = read_status_summary(handler._get_workdir(), player_id=player_id)
        vid = s.get("village_id")
        cmd_type = "TRAIN"
        payload = {"village_id": str(vid or ""), "unit": unit, "count": int(max(1, n_int))}
        from clients.game_api.quick_preflight import preflight_train, preflight_owned_village
        if not vid:
            # Preflight v2: missing_village fails closed WITH a last_action_report.
            run_preflight = (lambda: preflight_owned_village(None))
        else:
            _vdoc = handler._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
            _vmap = _vdoc.get("villages") if isinstance(_vdoc.get("villages"), dict) else {}
            run_preflight = (lambda v=_vmap.get(str(vid)), u=unit: preflight_train(v, u))
    elif path == "/api/game/quick/expedition":
        cmd_type = "EXPEDITION"
        payload = {}
    elif path == "/api/game/quick/scout":
        # TypeError covers missing coords (int(None)) — a bad player payload must be a
        # fail-closed 400 bad_coords, never a 500. (Matches /quick/raid + /quick/attack_npc.)
        try:
            x = int(body.get("x"))
            y = int(body.get("y"))
        except (OSError, UnicodeDecodeError, ValueError, TypeError):
            handler._send_json(400, {"error": "bad_coords"})
            return
        cmd_type = "SCOUT_SEND"
        # Forward the chosen scout count (1..5); the SCOUT_SEND handler consumes it.
        try:
            _cnt = int(body.get("count") or 3)
        except (TypeError, ValueError):
            _cnt = 3
        payload = {"to_x": x, "to_y": y, "count": max(1, min(5, _cnt))}
        # Preflight reads the same village the tick will use: first owned (sorted).
        from clients.game_api.quick_preflight import preflight_scout
        _vdoc = handler._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
        _vmap = _vdoc.get("villages") if isinstance(_vdoc.get("villages"), dict) else {}
        _owned = sorted([k for k, v in _vmap.items()
                         if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id)])
        run_preflight = (lambda v=(_vmap.get(_owned[0]) if _owned else None): preflight_scout(v))

    elif path == "/api/game/quick/raid":
        # Travel + battle resolve against a village at tile coords (must be occupied).
        try:
            x = int(body.get("x"))
            y = int(body.get("y"))
        except (OSError, UnicodeDecodeError, ValueError, TypeError):
            handler._send_json(400, {"error": "bad_coords"})
            return
        # Resolve target village by occupancy map
        workdir = handler._get_workdir()
        villages_doc = handler._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
        occ_doc = handler._load_json("occupied_tiles.json", {"schema": "occupancy_v1", "occupied": {}})
        vmap = villages_doc.get("villages") if isinstance(villages_doc.get("villages"), dict) else {}
        occ_map = occ_doc.get("occupied") if isinstance(occ_doc.get("occupied"), dict) else {}
        key = f"{x},{y}"
        to_village_id = occ_map.get(key) if isinstance(occ_map, dict) else None
        if not to_village_id or str(to_village_id) not in vmap:
            handler._send_json(404, {"error": "no_village_at_coords"})
            return
        # Find player's default village (first owned village)
        from_village_id = None
        for vid, v in vmap.items():
            if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id):
                from_village_id = str(vid)
                break
        from clients.game_api.quick_preflight import preflight_raid, preflight_owned_village
        if not from_village_id:
            # Preflight v2: missing_player_village fails closed WITH a last_action_report.
            cmd_type = "ATTACK"
            payload = {"from_village_id": "", "to_village_id": str(to_village_id), "troops": {"militia": 1}}
            run_preflight = (lambda: preflight_owned_village(None, code="missing_player_village"))
        else:
            if str(from_village_id) == str(to_village_id):
                handler._send_json(400, {"error": "cannot_attack_own_village"})
                return
            cmd_type = "ATTACK"
            from clients.game_api.quick_raid import resolve_raid_troops
            payload = {"from_village_id": str(from_village_id), "to_village_id": str(to_village_id),
                       "troops": resolve_raid_troops(vmap.get(str(from_village_id)) or {}, body)}
            tac = str(body.get("attacker_tactic") or body.get("tactic_id") or "").strip()
            if tac:
                payload["attacker_tactic"] = tac
            # Phase 4 HERO (2026-07-30): forward battle_loadout so hero
            # spells fire in field raids the same way they fire in dungeon
            # raids (dungeon_raid.py already builds this dict). Without
            # this forward, /api/game/quick/raid always ships an empty
            # hero_spellbook to battle_v1 -> hero is passive-only in raids
            # even when equipped with spell-granting gear/perks. Client
            # can send:
            #   body["battle_loadout"] = {"hero_spellbook": ["spell_id"], "tactic": "..."}
            # or the legacy shortcut:
            #   body["spell_id"] = "spell_id"
            bl_in = body.get("battle_loadout")
            if isinstance(bl_in, dict) and bl_in:
                payload["battle_loadout"] = dict(bl_in)
            else:
                sid = str(body.get("spell_id") or "").strip()
                if sid:
                    payload["battle_loadout"] = {"hero_spellbook": [sid]}
            run_preflight = (lambda v=vmap.get(str(from_village_id)): preflight_raid(v))
    elif path == "/api/game/quick/attack_npc":
        # Same as /quick/raid but asserts the target is an NPC camp/village.
        try:
            x = int(body.get("x"))
            y = int(body.get("y"))
        except (OSError, UnicodeDecodeError, ValueError, TypeError):
            handler._send_json(400, {"error": "bad_coords"})
            return
        workdir = handler._get_workdir()
        villages_doc = handler._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
        occ_doc = handler._load_json("occupied_tiles.json", {"schema": "occupancy_v1", "occupied": {}})
        vmap = villages_doc.get("villages") if isinstance(villages_doc.get("villages"), dict) else {}
        occ_map = occ_doc.get("occupied") if isinstance(occ_doc.get("occupied"), dict) else {}
        key = f"{x},{y}"
        to_village_id = occ_map.get(key) if isinstance(occ_map, dict) else None
        if not to_village_id or str(to_village_id) not in vmap:
            handler._send_json(404, {"error": "no_village_at_coords"})
            return
        tv = vmap.get(str(to_village_id))
        npc_ok = False
        if isinstance(tv, dict):
            npc = tv.get("npc")
            if isinstance(npc, dict) and npc.get("tier") is not None:
                npc_ok = True
        if not npc_ok:
            handler._send_json(400, {"error": "target_not_npc"})
            return
        from_village_id = None
        for vid, v in vmap.items():
            if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id):
                from_village_id = str(vid)
                break
        if not from_village_id:
            handler._send_json(400, {"error": "missing_player_village"})
            return
        cmd_type = "ATTACK"
        payload = {"from_village_id": str(from_village_id), "to_village_id": str(to_village_id), "troops": {"militia": 1}}
        # Phase 4 HERO (2026-07-30): mirror /quick/raid — forward tactic +
        # battle_loadout so the NPC-attack quick path also lets the hero's
        # active ability fire. Without this, /quick/attack_npc (the
        # taskmaster's "raid this NPC" one-shot) always shipped an empty
        # spellbook and the hero was passive-only against the tutorial NPC.
        tac_npc = str(body.get("attacker_tactic") or body.get("tactic_id") or "").strip()
        if tac_npc:
            payload["attacker_tactic"] = tac_npc
        bl_npc = body.get("battle_loadout")
        if isinstance(bl_npc, dict) and bl_npc:
            payload["battle_loadout"] = dict(bl_npc)
        else:
            sid_npc = str(body.get("spell_id") or "").strip()
            if sid_npc:
                payload["battle_loadout"] = {"hero_spellbook": [sid_npc]}
    elif path == "/api/game/quick/scan":
        # P5 (2026-07-20): SCAN_AREA had no player-reachable surface beyond the
        # one-shot spawn scan (radius 5) — a dungeon POI farther out could never
        # become "scanned", so map_guidance could never recommend it and the
        # key->dungeon rail dead-ended. (/quick/scout is SCOUT_SEND — village
        # espionage; its report never touches scanned_tiles.) Payload mirrors
        # the tile CTA the API already advertises: {x, y, radius 2}.
        try:
            x = int(body.get("x"))
            y = int(body.get("y"))
        except (OSError, UnicodeDecodeError, ValueError, TypeError):
            handler._send_json(400, {"error": "bad_coords"})
            return
        cmd_type = "SCAN_AREA"
        payload = {"x": x, "y": y, "radius": 2}
    elif path == "/api/game/quick/dungeon_enter":
        try:
            x = int(body.get("x"))
            y = int(body.get("y"))
        except (OSError, UnicodeDecodeError, ValueError, TypeError):
            handler._send_json(400, {"error": "bad_coords"})
            return
        # P10 (2026-07-20): this used to send DUNGEON_ENTER — the ALPHA door,
        # which requires physical travel and has no continuation UI; the client
        # intercepts it to the raid modal, but API callers (autoplayer, bots)
        # fell into the dead path. The quick route now drives the LIVE system
        # directly with a deterministic default party: fill command capacity
        # with militia alongside the gear-derived bodies, choice "hold" (the
        # modal's own default). The modal remains the place to pick a custom
        # squad/tactic.
        try:
            from game.mvp.dungeon_hero_model_v1 import (
                dungeon_cfg as _dhm_cfg, load_hero_level as _dhm_level,
                squad_capacity as _dhm_capacity)
            _wd0 = str(handler._get_workdir())
            _cap0 = int(_dhm_capacity(_dhm_cfg(_wd0), _dhm_level(_wd0, str(player_id))))
            import json as _json
            from pathlib import Path as _Path
            _vdoc0 = _json.loads((_Path(_wd0) / "villages.json").read_text(encoding="utf-8"))
            _vsrc0 = next((v for v in (_vdoc0.get("villages") or {}).values()
                           if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id)), {})
            _mg0 = _vsrc0.get("militia_gear") if isinstance(_vsrc0.get("militia_gear"), dict) else {}
            _gear_bodies = sum(max(0, int(v or 0)) for v in _mg0.values())
            _have_mil = int((_vsrc0.get("troops") or {}).get("militia") or 0)
            _send_mil = max(0, min(_have_mil, _cap0 - _gear_bodies))
        except (OSError, ValueError, TypeError, KeyError, ImportError, AttributeError):
            _send_mil = 3  # conservative fallback; the engine cap still binds
        cmd_type = "DUNGEON_RAID"
        payload = {"x": x, "y": y, "troops": {"militia": _send_mil}, "choice": "hold"}
    else:
        handler._send_json(404, {"error": "not_found", "path": path})
        return

    try:
        client_request_id = _get_client_request_id_or_fail(body)
    except ValueError:
        handler._send_json(400, {"error": "missing_client_request_id"})
        return
    try:
        if run_preflight is not None:
            run_preflight()
        res = write_command(
            workdir=handler._get_workdir(),
            player_id=player_id,
            command_type=cmd_type,
            payload=payload,
            client_request_id=client_request_id,
        )
    except WriterError as e:
        # Player-facing rejected commands still need a Last Action Report.
        # This keeps 400 responses observable without mutating truth.
        try:
            _lar_dir = Path(handler._get_workdir()) / "reports"
            _lar_dir.mkdir(parents=True, exist_ok=True)
            _lar_name = _last_action_report_filename(str(player_id))
            _lar_doc = {
                "schema": "last_action_report_v1",
                "ok": False,
                "status": "error",
                "action_type": str(cmd_type),
                "player_id": str(player_id),
                "tick": int((handler._load_world().get("tick") or 0) if isinstance(handler._load_world(), dict) else 0),
                "summary": f"{cmd_type} rejected: {e.code}",
                "reason_code": str(e.code),
                "reason_text": str(e),
                "next_hint": "Check the reason code, adjust the command payload, then retry.",
                "state_delta": {},
            }
            (_lar_dir / _lar_name).write_text(
                json.dumps(_lar_doc, sort_keys=True, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        except (OSError, ValueError, TypeError) as lar_exc:
            handler._send_json(400, {"error": e.code, "detail": str(e), "last_action_report_written": False, "last_action_report_error": f"{type(lar_exc).__name__}: {lar_exc}"})
            return
        handler._send_json(400, {"error": e.code, "detail": str(e), "summary": f"{cmd_type} rejected: {e.code}", "reason_code": str(e.code), "next_hint": "Check the reason code, adjust the command payload, then retry.", "state_delta": {}, "last_action_report_written": True})
        return
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        handler._send_json(500, {"error": "write_failed", "detail": str(e)})
        print("[OPS_WARN] game_api service swallowed exception", str(e))
        return

    # activity: quest claimed (logged when CLAIM_REWARD is submitted)
    try:
        if cmd_type == "CLAIM_REWARD":
            from game.mvp.activity import append_event
            qt = int(res.get("tick") or 0) if isinstance(res, dict) else 0
            qid = str(payload.get("quest_id") or "").strip()
            append_event(handler._get_workdir(), event_type="quest_claimed", tick=qt, player_id=str(player_id), payload={"quest_id": qid})
    except (OSError, UnicodeDecodeError, ValueError) as e:
        ops_warn("quest_claimed_event_failed", str(e))
        pass

    # Gameflow feed: every accepted quick action writes a last_action_report so the player
    # sees a result in the Reports panel even before the tick resolves. Logic lives in
    # clients/game_api/last_action_report.py (keeps service.py within its size contract).
    try:
        from clients.game_api.last_action_report import write_quick_action_report
        write_quick_action_report(
            workdir=handler._get_workdir(), player_id=str(player_id), cmd_type=str(cmd_type),
            payload=payload if isinstance(payload, dict) else {},
            tick=(int(res.get("tick") or 0) if isinstance(res, dict) else 0),
            filename_fn=_last_action_report_filename,
        )
    except (OSError, ValueError, TypeError, KeyError) as _e:
        ops_warn("quick_last_action_report_failed", str(_e))

    # Local play ergonomics: auto-advance one tick when AURION_AUTOTICK_ON_COMMAND=1
    try:
        auto = str(os.environ.get("AURION_AUTOTICK_ON_COMMAND") or "").strip() in ("1", "true", "TRUE", "yes", "YES", "on", "ON")
    except (OSError, UnicodeDecodeError, ValueError):
        auto = False
    if auto:
        try:
            from game.mvp.tick_runner import run_tick
            contract_path = Path(_repo_root()) / "game" / "contracts" / "game_contract_v0.json"
            run_tick(handler._get_workdir(), str(contract_path))
            if isinstance(res, dict):
                res = dict(res)
                res["auto_tick_applied"] = True
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError):
            if isinstance(res, dict):
                res = dict(res)
                res["auto_tick_applied"] = False

    handler._send_json(200, res)
    return
