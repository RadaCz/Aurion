from __future__ import annotations

import json
import urllib.request
import urllib.error
import os
from typing import Any, Dict, Optional
from pathlib import Path

from clients.telegram_bot.intents import intent_to_result
from clients.telegram_bot.mapping import parse_webapp_data
from game.client_writer import write_command
from game.mvp.status_cli import read_status_summary
from game.mvp.reports_cli import list_reports_for_player, read_report
from game.mvp.governance_read import list_active_proposals, format_proposal_summary
from game.world.map_generator import get_tile


def _fmt_quests(obj: Dict[str, Any]) -> str:
    if not isinstance(obj, dict):
        return "(invalid quests)"
    items = obj.get("items")
    if not isinstance(items, list) or not items:
        return "(no quests)"
    lines: list[str] = []
    for it in items[:20]:
        if not isinstance(it, dict):
            continue
        qid = str(it.get("quest_id") or "")
        title = str(it.get("title") or qid or "quest")
        done = bool(it.get("done"))
        claimed = bool(it.get("claimed"))
        mark = "✅" if done else "⬜"
        cmark = " (claimed)" if claimed else ""
        lines.append(f"{mark} {title}{cmark}")
    return "\n".join(lines) if lines else "(no quests)"


def _fmt_minimap(world_map: Dict[str, Any], player_id: str) -> str:
    """Render a tiny ASCII minimap.

    V = your village
    N = npc_village_0
    ? = unknown (fog)
    . = known tile
    """
    try:
        tiles = world_map.get("tiles")
        if not isinstance(tiles, list) or not tiles:
            return "(no map)"
        out: list[str] = []
        for row in tiles:
            if not isinstance(row, list):
                continue
            s = []
            for t in row:
                if not isinstance(t, dict):
                    s.append("?")
                    continue
                if t.get("unknown"):
                    s.append("?")
                    continue
                v = t.get("village")
                if isinstance(v, dict):
                    vid = str(v.get("village_id") or "")
                    oid = str(v.get("owner_id") or "")
                    if oid == player_id:
                        s.append("V")
                    elif vid == "npc_village_0":
                        s.append("N")
                    else:
                        s.append("X")
                else:
                    s.append(".")
            out.append("".join(s))
        return "\n".join(out[:25])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] telegram_bot swallowed exception', str(e))
        return "(map render failed)"

def player_id_from_telegram_user(user_id: int) -> str:
    return f"tg_{int(user_id)}"


def _player_id_from_tg(user_id: int) -> str:
    # backward-compatible alias
    return player_id_from_telegram_user(user_id)

def _request_id(chat_id: int, message_id: int) -> str:
    return f"tgmsg_{chat_id}_{message_id}"

def _load_first_village_id(workdir: str, player_id: str) -> Optional[str]:
    p = Path(workdir)/"villages.json"
    if not p.exists():
        return None
    v = json.loads(p.read_text(encoding="utf-8"))
    vs = v.get("villages") or {}
    owned = sorted([vid for vid, vv in vs.items() if (vv.get("owner_id") == player_id)])
    return owned[0] if owned else None


def _load_world_json(workdir: str) -> Dict[str, Any]:
    p = Path(workdir) / "world.json"
    if not p.exists():
        return {"error": "world_missing"}
    try:
        w = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] telegram_bot swallowed exception', str(e))
        return {"error": "world_parse_error"}
    return w if isinstance(w, dict) else {"error": "world_invalid"}


def _load_json_file(workdir: str, name: str, default: Dict[str, Any]) -> Dict[str, Any]:
    p = Path(workdir) / name
    if not p.exists():
        return dict(default)
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] telegram_bot swallowed exception', str(e))
        return dict(default)
    return obj if isinstance(obj, dict) else dict(default)


def _render_minimap_from_worldmap(workdir: str, player_id: str, cx: int, cy: int, radius: int) -> str:
    """Deterministic ASCII minimap for Telegram (/map).

    Uses truth files only:
    - occupied_tiles.json for occupancy
    - world_meta.json for seed (tile generation)

    Legend:
      V = center (your village)
      # = occupied (player village)
      N = occupied (npc)
      D = POI/dungeon
      . = empty
    """
    try:
        r = int(radius)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        r = 5
    r = max(2, min(10, r))

    meta = _load_json_file(workdir, "world_meta.json", {"schema": "world_meta_v1", "world_seed": "1"})
    seed = str(meta.get("world_seed") or "1")

    occ = _load_json_file(workdir, "occupied_tiles.json", {"schema": "occupancy_v1", "occupied": {}})
    omap = occ.get("occupied") if isinstance(occ, dict) else {}
    if not isinstance(omap, dict):
        omap = {}

    lines: list[str] = []
    for y in range(int(cy) - r, int(cy) + r + 1):
        row = []
        for x in range(int(cx) - r, int(cx) + r + 1):
            if x == int(cx) and y == int(cy):
                row.append("V")
                continue
            key = f"{int(x)},{int(y)}"
            ob = omap.get(key)
            if ob:
                s = str(ob)
                row.append("N" if s.startswith("npc") else "#")
                continue
            tile = get_tile(int(x), int(y), seed)
            poi = tile.get("poi") if isinstance(tile, dict) else None
            row.append("D" if isinstance(poi, dict) else ".")
        lines.append("".join(row))

    legend = "V=center  #=occupied  N=npc  D=poi/dungeon  .=empty"
    return legend + "\n```\n" + "\n".join(lines) + "\n```"



def _derive_quests_for_player(workdir: str, player_id: str) -> Dict[str, Any]:
    """Mirror /api/game/quests logic so Telegram can run without Web UI."""
    vdoc = _load_json_file(workdir, "villages.json", {"schema": "villages_v0", "villages": {}})
    vs = (vdoc.get("villages") or {}) if isinstance(vdoc, dict) else {}
    owned = None
    if player_id and isinstance(vs, dict):
        for vid, vv in vs.items():
            if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(player_id):
                owned = (str(vid), vv)
                break

    pdoc = _load_json_file(workdir, "players.json", {"schema": "players_v0", "players": {}})
    pm = (pdoc.get("players") or {}) if isinstance(pdoc, dict) else {}
    claimed: list[str] = []
    try:
        p = pm.get(str(player_id)) if isinstance(pm, dict) else None
        if isinstance(p, dict) and isinstance(p.get("claimed_quests"), list):
            claimed = [str(x) for x in p.get("claimed_quests") if isinstance(x, (str, int))]
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        claimed = []

    tiles = _load_json_file(workdir, "tiles.json", {"schema": "tiles_v0", "owners": {}})
    owners = (tiles.get("owners") or {}) if isinstance(tiles, dict) else {}
    if not isinstance(owners, dict):
        owners = {}

    items: list[Dict[str, Any]] = []

    def add(qid: str, title: str, done: bool, reward: Dict[str, Any]):
        items.append({
            "quest_id": qid,
            "title": title,
            "done": bool(done),
            "claimed": bool(qid in claimed),
            "reward": reward,
        })

    has_village = (owned is not None)
    add("q1_found_village", "Found village", has_village, {"food": 50})

    if owned is not None:
        vid, v = owned
        b = v.get("buildings") or {}
        t = v.get("troops") or {}

        add("q2_build_farm_lvl1", "Build farm lvl1", int(b.get("farm", 0) or 0) >= 1, {"wood": 50})
        add("q3_build_hq_lvl2", "Build HQ lvl2", int(b.get("hq", 0) or 0) >= 2, {"clay": 60})
        add("q4_build_wall_lvl1", "Build wall lvl1", int(b.get("wall", 0) or 0) >= 1, {"iron": 40})

        add("q5_train_5_militia", "Train 5 militia", int(t.get("militia", 0) or 0) >= 5, {"wood": 30, "clay": 30})
        add("q6_train_5_archers", "Train 5 archers", int(t.get("archer", 0) or 0) >= 5, {"wood": 40, "iron": 20})

        claimed_tiles = 0
        try:
            claimed_tiles = sum(1 for vv in owners.values() if str(vv) == str(player_id))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            claimed_tiles = 0
        add("q7_claim_3_tiles", "Claim 3 tiles", claimed_tiles >= 3, {"storage_bonus": 200})

        cap_reached = False
        try:
            world = _load_world_json(workdir)
            params = (world.get("params") or {}) if isinstance(world, dict) else {}
            base_cap = int(params.get("resource_cap", 500) or 500)
            wh = int(b.get("warehouse", 0) or 0)
            bonus = int(v.get("storage_bonus", 0) or 0)
            cap = int(base_cap + wh * 200 + bonus)
            res = (v.get("resources") or {}) if isinstance(v.get("resources"), dict) else {}
            for k in ("wood", "clay", "iron", "food"):
                if int(res.get(k, 0) or 0) >= cap:
                    cap_reached = True
                    break
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            cap_reached = False
        add("q8_reach_storage_cap", "Reach storage cap", cap_reached, {"wood": 80, "clay": 80})

        repdir = Path(workdir) / "reports"
        won_npc = False
        survived = 0
        try:
            for rp in repdir.glob("battle_*.json"):
                r = json.loads(rp.read_text(encoding="utf-8"))
                if not isinstance(r, dict):
                    continue
                if (
                    r.get("winner") == "ATTACKER"
                    and str(r.get("attacker_id")) == str(player_id)
                    and str(r.get("defender_id")) == "npc_village_0"
                ):
                    won_npc = True
                if str(r.get("defender_id") or "") == str(vid) and r.get("winner") == "DEFENDER":
                    survived += 1
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            won_npc = False
            survived = 0
        add("q9_win_battle_npc_village_0", "Win battle vs npc_village_0", won_npc, {"wood": 100})
        add("q10_survive_3_attacks", "Survive 3 attacks", survived >= 3, {"food": 150})

    return {"schema": "quests_v1", "items": items}

def _normalize_report_id(report_id: str | None, battle_id: str | None) -> Optional[str]:
    rid = (report_id or "").strip()
    bid = (battle_id or "").strip()
    if rid:
        return rid
    if not bid:
        return None
    # battle_id can be raw id or "battle_<id>" - normalize to filename
    if bid.endswith(".json"):
        return bid
    if bid.startswith("battle_"):
        return f"{bid}.json"
    return f"battle_{bid}.json"

def _load_replay_from_report(workdir: str, report_file: str) -> Dict[str, Any]:
    rep = read_report(workdir, report_file)
    if not isinstance(rep, dict) or rep.get("error"):
        return rep
    ref = rep.get("replay_ref") or {}
    path = ref.get("path")
    if not isinstance(path, str) or not path.strip():
        return {"error": "replay_not_found", "hint": "report has no replay_ref"}
    rp = Path(workdir)/path
    if not rp.exists():
        # try relative to workdir
        rp = Path(workdir)/"replays"/Path(path).name
    if not rp.exists():
        return {"error": "replay_file_missing", "path": path}
    try:
        replay = json.loads(rp.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] telegram_bot swallowed exception', str(e))
        return {"error": "replay_parse_error", "path": str(rp)}
    return {"status": "ok", "report": rep, "replay": replay}


def _replay_summary(bundle: Dict[str, Any]) -> Dict[str, Any]:
    """Return a compact replay summary to avoid wall-of-text in chat."""
    if bundle.get("error"):
        return bundle
    rep = bundle.get("report") or {}
    rpl = bundle.get("replay") or {}
    rounds = rpl.get("rounds") or []
    summary_rounds = []
    for rd in rounds[:10]:
        summary_rounds.append({
            "round": rd.get("round"),
            "attacker_hp": rd.get("attacker_hp"),
            "defender_hp": rd.get("defender_hp"),
            "attacker_morale": rd.get("attacker_morale"),
            "defender_morale": rd.get("defender_morale"),
            "events": rd.get("events"),
        })
    return {
        "status": "ok",
        "report_id": rep.get("report_id") or rep.get("file") or None,
        "tick": rep.get("tick"),
        "winner": rep.get("winner"),
        "reason": rep.get("reason"),
        "losses": rep.get("losses"),
        "loot": rep.get("loot"),
        "rounds": summary_rounds,
        "outcome": (rpl.get("outcome") or {}),
    }



## NOTE: quest computation is implemented below as SSOT using game.mvp.quests_v1.


def _mini_map_text(workdir: str, player_id: str, radius: int = 3) -> str:
    """Tiny ASCII mini-map around player's first village."""
    import json
    from pathlib import Path
    vpath = Path(workdir)/"villages.json"
    villages = json.loads(vpath.read_text(encoding="utf-8")) if vpath.exists() else {"villages":{}}
    vs=villages.get("villages") or {}
    owned=[]
    for vid,vv in (vs.items() if isinstance(vs, dict) else []):
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(player_id):
            owned.append((str(vid), vv))
    owned.sort(key=lambda t: t[0])
    if not owned:
        return "(no village)"
    v=owned[0][1]
    cx,cy=int(v.get("x") or 0), int(v.get("y") or 0)
    wmeta = Path(workdir)/"world_meta.json"
    seed="1"
    if wmeta.exists():
        try:
            seed=str((json.loads(wmeta.read_text(encoding="utf-8")) or {}).get("world_seed") or "1")
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            seed="1"
    legend={"plains":".","forest":"F","hills":"^","mountains":"M","lake":"~","swamp":"S"}
    lines=[]
    for dy in range(-radius, radius+1):
        row=[]
        for dx in range(-radius, radius+1):
            x=cx+dx; y=cy+dy
            if dx==0 and dy==0:
                row.append("V")
                continue
            t=get_tile(x,y,seed)
            terr=str((t or {}).get("terrain") or "plains")
            row.append(legend.get(terr,"?"))
        lines.append("".join(row))
    return "\n".join(lines)

def _ensure_player_and_village(workdir: str, player_id: str, req_id: str) -> Dict[str, Any]:
    vid = _load_first_village_id(workdir, player_id)
    if vid:
        return {"queued": False, "noop": True, "reason": "village_exists", "village_id": vid}
    return write_command(workdir, player_id=player_id, command_type="FOUND_VILLAGE",
                         payload={"name": player_id}, client_request_id=req_id)


def _player_exists(workdir: str, player_id: str) -> bool:
    p = Path(workdir) / "players.json"
    if not p.exists():
        return False
    try:
        players = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] telegram_bot swallowed exception', str(e))
        return False
    m = players.get("players") if isinstance(players, dict) else None
    return isinstance(m, dict) and player_id in m



def _compute_quests(workdir: str, player_id: str) -> Dict[str, Any]:
    """Compute the same quest list as the Web API (/api/game/quests)."""
    try:
        from game.mvp.quests_v1 import compute_player_quests
        res = compute_player_quests(workdir, player_id=str(player_id))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] telegram_bot swallowed exception', str(e))
        return {"schema": "quests_v2", "items": []}

    if not isinstance(res, dict) or not bool(res.get("ok")):
        return {"schema": "quests_v2", "items": []}

    items = res.get("quests", [])
    if not isinstance(items, list):
        items = []

    # Telegram uses the same shape as Web API: {schema, items}.
    return {
        "schema": "quests_v2",
        "items": items,
        "active_quest_id": res.get("active_quest_id"),
        "progress": res.get("progress", {}),
    }



def _mini_map_text(workdir: str, player_id: str, radius: int = 3) -> Dict[str, Any]:
    """Return a small deterministic minimap (text) around player's first village."""
    radius = max(1, min(8, int(radius)))
    vid = _load_first_village_id(workdir, player_id)
    if not vid:
        return {"error": "no_village", "hint": "use /start first"}
    vdoc = json.loads((Path(workdir)/"villages.json").read_text(encoding="utf-8"))
    v = (vdoc.get("villages") or {}).get(vid) if isinstance(vdoc, dict) else None
    if not isinstance(v, dict):
        return {"error": "no_village", "hint": "use /start first"}
    cx, cy = int(v.get("x") or 0), int(v.get("y") or 0)
    w = _load_world_json(workdir)
    seed = str(w.get("seed") or "1")
    rows = []
    for dy in range(-radius, radius + 1):
        row = []
        for dx in range(-radius, radius + 1):
            x, y = cx + dx, cy + dy
            tile = get_tile(x, y, seed)
            t = str(tile.get("terrain") or "?")
            ch = {
                "plains": ".",
                "forest": "F",
                "hills": "^",
                "mountains": "M",
                "lake": "~",
                "swamp": "S",
            }.get(t, "?")
            if dx == 0 and dy == 0:
                ch = "V"
            row.append(ch)
        rows.append("".join(row))
    return {"status": "ok", "center": {"x": cx, "y": cy}, "radius": radius, "text": "\n".join(rows)}


def handle_payload(workdir: str, user_id: int, chat_id: int, message_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    pid = _player_id_from_tg(user_id)
    req_id = _request_id(chat_id, message_id)
    r = intent_to_result(payload)

    if r.kind == "error":
        return {"error": "bad_intent", "message": r.message}

    if r.kind == "start":
        return _ensure_player_and_village(workdir, pid, req_id)

    if r.kind == "status":
        return read_status_summary(workdir, player_id=pid)

    if r.kind == "quests":
        return _compute_quests(workdir, pid)

    if r.kind == "map":
        return _mini_map_text(workdir, pid, radius=5)

    if r.kind == "dao_list":
        w = _load_world_json(workdir)
        if w.get("error"):
            return w
        props = list_active_proposals(w)
        lines = [format_proposal_summary(p) for p in props]
        return {
            "status": "ok",
            "epoch_id": w.get("epoch_id"),
            "epoch_ruleset_id": w.get("epoch_ruleset_id"),
            "active_proposals": props,
            "text": "\n".join(lines) if lines else "(no active proposals)",
        }

    if r.kind == "report_list":
        return {"reports": list_reports_for_player(workdir, pid)}

    if r.kind == "report_show":
        return read_report(workdir, str(r.report_id or ""))

    if r.kind == "replay_show":
        rid = _normalize_report_id(r.report_id, getattr(r, "battle_id", None))
        if not rid:
            return {"error":"missing_replay_id","hint":"provide report_id or battle_id"}
        bundle = _load_replay_from_report(workdir, rid)
        return _replay_summary(bundle)

    if r.kind == "command" and isinstance(r.command, dict):
        ctype = r.command.get("type")
        cp = r.command.get("payload") or {}
        # Ensure idempotence key for writer dedupe
        if "client_request_id" in r.command and r.command.get("client_request_id"):
            req_id = str(r.command.get("client_request_id"))
        else:
            req_id = f"tg_{user_id}_{message_id}"
        # Fill village ids for UX if missing
        if ctype in ("BUILD","TRAIN"):
            vid = cp.get("village_id") or _load_first_village_id(workdir, pid)
            if not vid:
                return {"error": "no_village", "hint": "use /start first"}
            cp = dict(cp)
            cp["village_id"] = vid
        if ctype == "ATTACK":
            cp = dict(cp)
            cp["from_village_id"] = cp.get("from_village_id") or _load_first_village_id(workdir, pid)
            if not cp.get("from_village_id"):
                return {"error": "no_village", "hint": "use /start first"}
        return write_command(workdir, player_id=pid, command_type=str(ctype), payload=cp, client_request_id=req_id)

    return {"error": "unknown"}

def main():
    from telegram import Update
    from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN not set")

    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    args = ap.parse_args()
    workdir = args.workdir

    async def reply(update: Update, context: ContextTypes.DEFAULT_TYPE, payload: Dict[str, Any]):
        u = update.effective_user
        m = update.effective_message
        resp = handle_payload(workdir, u.id, m.chat_id, m.message_id, payload)
        await m.reply_text(json.dumps(resp, ensure_ascii=False, sort_keys=True))

        # Lightweight notification: if an expedition arrives, notify the player once.
        try:
            await _notify_inbox(update, workdir, u.id)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print("[OPS_WARN] telegram notify_inbox failed", str(e))

    async def _notify_inbox(update: Update, workdir: str, tg_user_id: int) -> None:
        """Fetch recent inbox events and notify about new EXPEDITION_ARRIVED."""
        pid = player_id_from_telegram_user(tg_user_id)
        game_api_port = os.environ.get("GAME_API_PORT", "8098")
        # persistent per-workdir state
        from pathlib import Path
        st_path = Path(workdir) / "telegram_bot_state.json"
        st = {"notified": []}
        if st_path.exists():
            try:
                st = json.loads(st_path.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print("[OPS_WARN] telegram state read failed", str(e))
                st = {"notified": []}
        notified = set(st.get("notified") or [])

        try:
            req = urllib.request.Request(
                url=f"http://127.0.0.1:{game_api_port}/api/game/inbox?player_id={pid}",
                headers={"X-AURION-BOT": "1"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=2) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw) if raw else {}
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print("[OPS_WARN] telegram inbox fetch failed", str(e))
            return

        evs = data.get("events") if isinstance(data, dict) else None
        if not isinstance(evs, list):
            return
        new_ids = []
        for ev in evs:
            if not isinstance(ev, dict):
                continue
            if ev.get("type") != "EXPEDITION_ARRIVED":
                continue
            eid = str(ev.get("id") or "")
            if not eid or eid in notified:
                continue
            pl = ev.get("payload") or {}
            job_id = (pl.get("job_id") if isinstance(pl, dict) else None)
            await update.effective_message.reply_text(f"📨 Expedition arrived! job_id={job_id}")
            new_ids.append(eid)

        if new_ids:
            notified.update(new_ids)
            # keep last 200 ids to prevent growth
            st["notified"] = sorted(list(notified))[-200:]
            try:
                st_path.write_text(json.dumps(st, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print("[OPS_WARN] telegram state write failed", str(e))

    async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
        u = update.effective_user
        m = update.effective_message
        pid = player_id_from_telegram_user(u.id)
        # Decide journey by asking Game API (authoritative).
        me = None
        api_reachable = True
        game_api_port = os.environ.get("GAME_API_PORT", "8098")
        try:
            req = urllib.request.Request(
                # /api/game/profile returns 404 when player is not registered.
                url=f"http://127.0.0.1:{game_api_port}/api/game/profile?player_id={pid}",
                headers={"X-AURION-BOT": "1"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=2) as resp:
                raw = resp.read().decode("utf-8")
                if resp.status == 200 and raw:
                    me = json.loads(raw)
        except urllib.error.HTTPError as e:
            # 404 => not registered
            if int(getattr(e, "code", 0) or 0) == 404:
                me = None
            else:
                me = None
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            api_reachable = False

        if not api_reachable:
            await m.reply_text("Game API not reachable. Start the beta stack first (RUN_BETA_STACK.cmd).")
            return

        exists = bool(me) if me is not None else False

        miniapp_port = os.environ.get("MINIAPP_PORT", "8088")
        miniapp_url = os.environ.get("MINIAPP_URL") or f"http://127.0.0.1:{miniapp_port}"
        if not exists:
            url = f"{miniapp_url.rstrip('/')}/?mode=register"
        else:
            cx = None
            cy = None
            try:
                cx = int(me.get("x")) if isinstance(me, dict) else None
                cy = int(me.get("y")) if isinstance(me, dict) else None
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                cx = None; cy = None
            if cx is not None and cy is not None:
                url = f"{miniapp_url.rstrip('/')}/?mode=play&cx={cx}&cy={cy}"
            else:
                url = f"{miniapp_url.rstrip('/')}/?mode=play"

        from telegram import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("Open Aurion", web_app=WebAppInfo(url=url))]])
        txt = "Welcome back." if exists else "Welcome! Open the miniapp, choose your spawn, then wait a moment for the tick to apply registration."
        await m.reply_text(txt, reply_markup=kb)

    async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
        await reply(update, context, {"intent":"status"})

    async def cmd_build(update: Update, context: ContextTypes.DEFAULT_TYPE):
        # UX aliases for Travian-like production buildings.
        arg = (context.args[0] if context.args else "farm").strip().lower()
        aliases = {
            "wood": "lumberyard",
            "lumber": "lumberyard",
            "lumberyard": "lumberyard",
            "clay": "clay_pit",
            "claypit": "clay_pit",
            "clay_pit": "clay_pit",
            "iron": "iron_mine",
            "ironmine": "iron_mine",
            "iron_mine": "iron_mine",
            "crop": "crop_field",
            "food": "crop_field",
            "cropfield": "crop_field",
            "crop_field": "crop_field",
            "farm": "farm",
        }
        b = aliases.get(arg, arg)
        await reply(update, context, {"intent": "build", "building": b})

    async def cmd_train(update: Update, context: ContextTypes.DEFAULT_TYPE):
        unit = context.args[0] if len(context.args)>=1 else "militia"
        count = int(context.args[1]) if len(context.args)>=2 else 1
        await reply(update, context, {"intent":"train","unit":unit,"count":count})

    async def cmd_send(update: Update, context: ContextTypes.DEFAULT_TYPE):
        to_vid = context.args[0] if len(context.args)>=1 else ""
        militia = int(context.args[1]) if len(context.args)>=2 else 1
        await reply(update, context, {"intent":"send","to_village_id":to_vid,"troops":{"militia":militia}})

    async def cmd_attack(update: Update, context: ContextTypes.DEFAULT_TYPE):
        # Alias for /send (Travian wording)
        await cmd_send(update, context)

    async def cmd_attack_npc(update: Update, context: ContextTypes.DEFAULT_TYPE):
        # /attack_npc [militia]
        u = update.effective_user
        m = update.effective_message
        pid = player_id_from_telegram_user(u.id)
        militia = int(context.args[0]) if (context.args and str(context.args[0]).isdigit()) else 5
        vid = _load_first_village_id(workdir, pid)
        if not vid:
            await m.reply_text(json.dumps({"error":"no_village","hint":"use /start first"}, ensure_ascii=False, sort_keys=True))
            return
        # Always use deterministic fixed NPC id
        resp = write_command(
            workdir,
            player_id=pid,
            command_type="ATTACK",
            payload={"from_village_id": vid, "to_village_id": "npc_village_0", "troops": {"militia": militia}},
            client_request_id=_request_id(m.chat_id, m.message_id),
        )
        await m.reply_text(json.dumps(resp, ensure_ascii=False, sort_keys=True))

    async def cmd_quests(update: Update, context: ContextTypes.DEFAULT_TYPE):
        u = update.effective_user
        m = update.effective_message
        pid = player_id_from_telegram_user(u.id)
        q = _compute_quests(workdir, pid)
        await m.reply_text(_fmt_quests(q))

    async def cmd_season(update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show season objectives score + top 3 objectives."""
        m = update.effective_message
        try:
            from game.mvp.season_objectives_v1 import compute_season_objectives
            obj = compute_season_objectives(workdir)
            if not isinstance(obj, dict):
                await m.reply_text("(season objectives unavailable)")
                return
            score = int(obj.get("score") or 0)
            objectives = obj.get("objectives") if isinstance(obj.get("objectives"), list) else []
            top3 = [o for o in objectives if isinstance(o, dict)][:3]
            lines = [f"Season Score: {score}"]
            for o in top3:
                title = str(o.get("title") or "")
                have = int(o.get("have") or 0)
                need = int(o.get("need") or 0)
                done = bool(o.get("done"))
                mark = "✅" if done else "⬜"
                lines.append(f"{mark} {title}: {have}/{need}")
            await m.reply_text("\n".join(lines))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError, ImportError) as e:
            await m.reply_text("(season objectives unavailable)")

    async def cmd_claim(update: Update, context: ContextTypes.DEFAULT_TYPE):
        # /claim <x> <y>
        m = update.effective_message
        u = update.effective_user
        pid = player_id_from_telegram_user(u.id)
        try:
            x = int(context.args[0])
            y = int(context.args[1])
        except (IndexError, ValueError, TypeError):
            await m.reply_text("usage: /claim <x> <y>")
            return
        resp = write_command(
            workdir,
            player_id=pid,
            command_type="CLAIM_TILE",
            payload={"x": int(x), "y": int(y)},
            client_request_id=_request_id(m.chat_id, m.message_id),
        )
        await m.reply_text(json.dumps(resp, ensure_ascii=False, sort_keys=True))

    async def cmd_map(update: Update, context: ContextTypes.DEFAULT_TYPE):
        # /map [radius]
        m = update.effective_message
        u = update.effective_user
        pid = player_id_from_telegram_user(u.id)
        radius = 5
        try:
            if context.args:
                radius = max(2, min(10, int(context.args[0])))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            radius = 5
        # Determine center from village if exists
        villages = _load_json_file(workdir, "villages.json", {"schema":"villages_v0","villages":{}})
        vmap = villages.get("villages") if isinstance(villages, dict) else {}
        cx, cy = 0, 0
        if isinstance(vmap, dict):
            owned = sorted([(vid, vv) for vid, vv in vmap.items() if isinstance(vv, dict) and str(vv.get("owner_id") or "") == pid], key=lambda t: str(t[0]))
            if owned:
                vv = owned[0][1]
                try:
                    cx, cy = int(vv.get("x") or 0), int(vv.get("y") or 0)
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                    cx, cy = 0, 0
        # Render minimap from saved map generator
        text = _render_minimap_from_worldmap(workdir, pid, cx, cy, radius)
        await m.reply_text(text)

    async def cmd_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
        await reply(update, context, {"intent":"reports"})

    async def cmd_reports(update: Update, context: ContextTypes.DEFAULT_TYPE):
        # Alias
        await cmd_report(update, context)

    async def cmd_dao_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
        await reply(update, context, {"intent": "dao_list"})

    async def cmd_dao_ruleset(update: Update, context: ContextTypes.DEFAULT_TYPE):
        rs = context.args[0] if context.args else "base_v1"
        await reply(update, context, {"intent": "dao_propose_ruleset", "ruleset_id": rs})

    async def cmd_dao_epoch(update: Update, context: ContextTypes.DEFAULT_TYPE):
        rs = context.args[0] if context.args else None
        p: Dict[str, Any] = {"intent": "dao_start_epoch"}
        if rs:
            p["ruleset_id"] = rs
        await reply(update, context, p)

    async def cmd_dao_vote(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if len(context.args) < 2:
            await update.effective_message.reply_text("Usage: /dao_vote <proposal_id> yes|no")
            return
        pid = context.args[0]
        v = context.args[1]
        await reply(update, context, {"intent": "dao_vote", "proposal_id": pid, "vote": v})

    async def on_webapp(update: Update, context: ContextTypes.DEFAULT_TYPE):
        u = update.effective_user
        m = update.effective_message
        wad = getattr(m, "web_app_data", None)
        if not wad or not getattr(wad, "data", None):
            return
        r = parse_webapp_data(wad.data)
        payload = {"intent":"status"} if r.kind=="error" else json.loads(wad.data)
        await reply(update, context, payload)

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("build", cmd_build))
    app.add_handler(CommandHandler("train", cmd_train))
    # Combat / map / quests (public alpha parity)
    app.add_handler(CommandHandler("send", cmd_send))
    app.add_handler(CommandHandler("attack", cmd_attack))
    # Back-compat: command name is "attacknpc" but implementation is cmd_attack_npc.
    app.add_handler(CommandHandler("attacknpc", cmd_attack_npc))
    app.add_handler(CommandHandler("map", cmd_map))
    app.add_handler(CommandHandler("quests", cmd_quests))
    app.add_handler(CommandHandler("season", cmd_season))
    app.add_handler(CommandHandler("claim", cmd_claim))

    # Reports
    app.add_handler(CommandHandler("report", cmd_report))
    app.add_handler(CommandHandler("reports", cmd_report))
    app.add_handler(CommandHandler("dao_list", cmd_dao_list))
    app.add_handler(CommandHandler("dao_ruleset", cmd_dao_ruleset))
    app.add_handler(CommandHandler("dao_epoch", cmd_dao_epoch))
    app.add_handler(CommandHandler("dao_vote", cmd_dao_vote))
    app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, on_webapp))
    app.run_polling()

if __name__ == "__main__":
    main()
