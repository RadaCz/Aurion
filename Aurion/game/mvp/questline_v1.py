from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


QUEST_CHAIN_V1: List[Dict[str, Any]] = [
    {"id": "scan_tile", "title": "Scout a nearby tile"},
    {"id": "start_build", "title": "Start a building"},
    {"id": "finish_build", "title": "Finish a building"},
    {"id": "attack_npc", "title": "Attack an NPC camp"},
    {"id": "loot", "title": "Loot from battle"},
    {"id": "market", "title": "Use the market"},
    {"id": "attack_player", "title": "Attack a player target"},
]


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    out: List[Dict[str, Any]] = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        try:
            v = json.loads(ln)
        except (ValueError, TypeError, json.JSONDecodeError) as e:
            raise AssertionError("QUESTLINE_JSONL_PARSE_FAILED") from e
        if isinstance(v, dict):
            out.append(v)
    return out


def _read_report_files(reports_dir: Path) -> List[Dict[str, Any]]:
    if not reports_dir.exists():
        return []
    out: List[Dict[str, Any]] = []
    for p in sorted(reports_dir.glob("*.json"), key=lambda pp: pp.name):
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
            raise AssertionError("QUESTLINE_REPORT_PARSE_FAILED") from e
        if isinstance(doc, dict):
            out.append(doc)
    return out


def quest_rewards_v1(step_id: str) -> Dict[str, Any]:
    """Deterministic reward table (ops/UI). Does not mutate TRUTH."""
    sid = str(step_id or "")
    table = {
        "scan_tile": {"resources": {"food": 5}},
        "start_build": {"resources": {"wood": 10}},
        "finish_build": {"resources": {"clay": 10}},
        "attack_npc": {"resources": {"iron": 10}},
        "loot": {"resources": {"food": 5}},
        "market": {"resources": {"wood": 5, "clay": 5}},
        "attack_player": {"resources": {"iron": 5, "food": 5}},
    }
    return table.get(sid, {"resources": {}})


def quest_flavor_for_step(step_id: str) -> Dict[str, str]:
    """Presentation flavor for legacy questline_v1 steps."""
    table = {
        "scan_tile": {"fun_reason": "The map starts with scouting.", "unlock_hint": "Targets appear around your village.",
                      "reward_moment": "+5 food"},
        "attack_npc": {"fun_reason": "First combat — the game opens up here.", "unlock_hint": "Loot and the quest chain.",
                       "reward_moment": "+10 iron"},
        "loot": {"fun_reason": "Raid loot feeds your economy.", "unlock_hint": "Stronger army.",
                 "reward_moment": "+5 food"},
    }
    return dict(table.get(str(step_id or ""), {}))


def compute_quest_progress(workdir: str, player_id: str) -> Dict[str, Any]:
    """Compute questline progress from logs (read-only, deterministic)."""
    wd = Path(workdir)
    cmds = _read_jsonl(wd / "commands.jsonl")
    evs = _read_jsonl(wd / "events.jsonl")
    trades = _read_jsonl(wd / "trade_events.jsonl")
    reports = _read_report_files(wd / "reports")

    pid = str(player_id or "")

    def _has_command(typ: str, pred) -> bool:
        for c in cmds:
            if str(c.get("player_id") or "") != pid:
                continue
            if str(c.get("type") or "") != typ:
                continue
            payload = c.get("payload") if isinstance(c.get("payload"), dict) else {}
            if pred(payload):
                return True
        return False

    def _has_event(typ: str, pred) -> bool:
        for e in evs:
            if str(e.get("type") or "") != typ:
                continue
            payload = e.get("payload") if isinstance(e.get("payload"), dict) else {}
            if pred(payload):
                return True
        return False

    # scan_tile: SCOUT_SEND or SCAN_TILE command
    scan_ok = _has_command("SCOUT_SEND", lambda p: True) or _has_command("SCAN_TILE", lambda p: True)
    # start_build: BUILD or VILLAGE_BUILD_START
    start_build_ok = _has_command("BUILD", lambda p: True) or _has_command("VILLAGE_BUILD_START", lambda p: True)
    # finish_build: any report with build finish marker
    finish_build_ok = False
    for r in reports:
        t = str(r.get("type") or "").upper()
        if t in ("BUILD_FINISH", "VILLAGE_BUILD_FINISH", "VILLAGE_UPGRADE_FINISH"):
            finish_build_ok = True
            break
    # attack_npc: ATTACK to npc_village
    attack_npc_ok = _has_command("ATTACK", lambda p: str(p.get("to_village_id") or "").startswith("npc_"))
    # loot: any battle report with loot>0
    loot_ok = False
    for r in reports:
        loot = r.get("loot") if isinstance(r.get("loot"), dict) else {}
        if any(int(loot.get(k) or 0) > 0 for k in sorted(loot.keys())):
            loot_ok = True
            break
    # market: a market interaction (open/list/accept/buy).
    market_ok = False
    for t in trades:
        if str(t.get("player_id") or t.get("owner_id") or "") != pid:
            continue
        tt = str(t.get("type") or "")
        if tt in ("MARKET_OPEN", "TRADE_CREATE_REQUEST", "TRADE_ACCEPT_REQUEST", "TRADE_CANCEL_REQUEST", "ITEM_TRADE_COMMIT"):
            market_ok = True
            break
    if not market_ok:
        market_ok = _has_command("HERO_MARKET_LIST", lambda p: True) or _has_command("HERO_MARKET_BUY", lambda p: True)

    # attack_player: must have a PvP battle resolved (not just a command intent).
    # This makes the questline lead to the dopamine loop: click -> report + replay.
    attack_player_ok = False
    for r in reports:
        # battle reports use schema battle_report_v1 and are stored as battle_<event>.json
        schema = str(r.get("schema") or "")
        if schema != "battle_report_v1":
            continue
        if str(r.get("attacker_id") or "") != pid:
            continue
        dst_vid = str(r.get("to") or "")
        if not dst_vid:
            continue
        if dst_vid.startswith("npc_"):
            continue
        attack_player_ok = True
        break

    done_by_id = {
        "scan_tile": bool(scan_ok),
        "start_build": bool(start_build_ok),
        "finish_build": bool(finish_build_ok),
        "attack_npc": bool(attack_npc_ok),
        "loot": bool(loot_ok),
        "market": bool(market_ok),
        "attack_player": bool(attack_player_ok),
    }
    steps_out: List[Dict[str, Any]] = []
    for s in QUEST_CHAIN_V1:
        sid = str(s.get("id") or "")
        steps_out.append({
            "id": sid,
            "title": str(s.get("title") or ""),
            "done": bool(done_by_id.get(sid) is True),
            "reward": quest_rewards_v1(sid),
        })

    all_done = all(bool(done_by_id.get(str(s.get("id") or "")) is True) for s in QUEST_CHAIN_V1)
    return {
        "schema": "questline_progress_v1",
        "player_id": pid,
        "all_done": bool(all_done),
        "steps": steps_out,
    }
