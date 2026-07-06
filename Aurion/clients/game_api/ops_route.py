"""GET ops/activity routes — extracted from service.py (deduped stub + shadow handlers)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs


def _load_json_file(path: Path, default: dict) -> dict:
    try:
        raw = path.read_text(encoding="utf-8")
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else default
    except (OSError, UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
        return default


def handle_ops_get(handler: Any, path: str, u: Any) -> bool:
    if path == "/api/game/activity":
        q = parse_qs(u.query or "")
        player_id = str((q.get("player_id") or [""])[0] or "").strip() or None
        try:
            limit = int((q.get("limit") or ["50"])[0] or 50)
        except (OSError, UnicodeDecodeError, ValueError, TypeError):
            limit = 50
        from game.mvp.activity import list_events

        out = list_events(handler._get_workdir(), player_id=player_id, limit=int(limit))
        payload = out if isinstance(out, dict) else {"ok": True, "items": []}
        handler._send_json(200, {"schema": "activity_v1", **payload})
        return True

    if path != "/api/game/ops/status":
        return False

    wd = Path(handler._get_workdir())
    world = handler._load_world()
    tick = int((world.get("tick") or 0) if isinstance(world, dict) else 0)
    season = (world.get("season") or {}) if isinstance(world, dict) else {}
    season_id = season.get("season_id") if isinstance(season, dict) else None

    out: dict[str, Any] = {"schema": "ops_status_v1", "ok": True, "workdir": str(wd), "tick": tick}
    try:
        players = handler._load_json("players.json", {"schema": "players_v1", "players": {}})
        pmap = (players.get("players") or {}) if isinstance(players, dict) else {}
        out["players_count"] = int(len(pmap)) if isinstance(pmap, dict) else 0
    except (OSError, ValueError, TypeError, KeyError):
        out["players_count"] = 0
    try:
        villages = handler._load_json("villages.json", {"schema": "villages_v1", "villages": {}})
        vmap = (villages.get("villages") or {}) if isinstance(villages, dict) else {}
        out["villages_count"] = int(len(vmap)) if isinstance(vmap, dict) else 0
    except (OSError, ValueError, TypeError, KeyError):
        out["villages_count"] = 0

    try:
        from game.mvp.dao_engine_v1 import load_dao_state

        ds = load_dao_state(workdir=wd)
        props = ds.get("proposals") if isinstance(ds, dict) else []
        votes = ds.get("votes") if isinstance(ds, dict) else {}
        out["dao_proposals_count"] = int(len(props)) if isinstance(props, list) else 0
        out["dao_votes_count"] = int(len(votes)) if isinstance(votes, dict) else 0
    except (OSError, ValueError, TypeError, ImportError, KeyError):
        out["dao_proposals_count"] = 0
        out["dao_votes_count"] = 0

    try:
        st_path = wd / ".aurion" / "status" / "stack_status.json"
        if st_path.exists():
            st = json.loads(st_path.read_text(encoding="utf-8"))
            if isinstance(st, dict):
                out["supervisor"] = {
                    "state": st.get("state"),
                    "stop_reason": st.get("stop_reason"),
                    "rounds_completed": st.get("rounds_completed"),
                }
    except (OSError, ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError, KeyError):
        pass

    pdoc = _load_json_file(wd / "players.json", {"schema": "players_v0", "players": {}})
    pm = (pdoc.get("players") or {}) if isinstance(pdoc, dict) else {}
    players_count = len(pm) if isinstance(pm, dict) else 0

    mdoc = _load_json_file(wd / "market.json", {"schema": "market_v0", "seq": 1, "offers": {}})
    offers = (mdoc.get("offers") or {}) if isinstance(mdoc, dict) else {}
    open_n = 0
    locked_n = 0
    if isinstance(offers, dict):
        for _oid, off in offers.items():
            if not isinstance(off, dict):
                continue
            st = str(off.get("status") or "")
            if st == "OPEN":
                open_n += 1
            elif st == "LOCKED":
                locked_n += 1

    jp = wd / "trade_events.jsonl"
    req: set[str] = set()
    com: set[str] = set()
    if jp.exists():
        try:
            lines = jp.read_text(encoding="utf-8").splitlines()[-20000:]
        except (OSError, UnicodeDecodeError, ValueError):
            lines = []
        for line in lines:
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except (OSError, UnicodeDecodeError, ValueError):
                continue
            if not isinstance(ev, dict):
                continue
            tid = str(ev.get("trade_id") or "")
            if not tid:
                continue
            if ev.get("type") == "TRADE_ACCEPT_REQUEST":
                req.add(tid)
            elif ev.get("type") == "TRADE_ACCEPT_COMMIT":
                com.add(tid)
    pending = len([x for x in req if x not in com])

    ap = wd / "activity_events.jsonl"
    activity_lines = 0
    if ap.exists():
        try:
            activity_lines = len([x for x in ap.read_text(encoding="utf-8").splitlines() if x.strip()])
        except (OSError, UnicodeDecodeError, ValueError):
            activity_lines = 0

    pvp_enabled = str(os.environ.get("AURION_PVP_EXPERIMENT") or "").strip() in (
        "1",
        "true",
        "TRUE",
        "yes",
        "YES",
        "on",
        "ON",
    )

    out["season_id"] = season_id
    out["players"] = int(players_count)
    out["market"] = {"open": int(open_n), "locked": int(locked_n)}
    out["trades"] = {"pending": int(pending)}
    out["activity"] = {"lines": int(activity_lines)}
    out["flags"] = {"pvp_experiment": bool(pvp_enabled)}
    handler._send_json(200, out)
    return True
