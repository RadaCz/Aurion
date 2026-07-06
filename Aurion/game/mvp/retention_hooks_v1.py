"""Retention hooks v1 — read-only cliffhangers, daily surface, session summary.

Surfaces reasons to return tomorrow without mutating game truth.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from game.mvp.daily_quests_v2 import compute_daily_quests
from game.mvp.daily_rewards_v1 import load_daily_rewards_state
from game.mvp.metrics import day_id_from_tick, day_len_ticks
from game.mvp.world_config import load_world_config

_SCHEMA = "retention_surface_v1"

_BLD_NAMES = {
    "farm": "Farm",
    "warehouse": "Warehouse",
    "barracks": "Barracks",
    "hq": "Command post",
    "lumberyard": "Lumberyard",
    "clay_pit": "Clay pit",
    "iron_mine": "Iron mine",
    "crop_field": "Field",
    "wall": "Wall",
    "workshop": "Workshop",
}


def _ticks_until_day_reset(workdir: str, *, tick: int) -> int:
    dl = day_len_ticks(workdir)
    rem = dl - (int(tick) % dl)
    return int(rem if rem > 0 else dl)


def _daily_claimed_today(workdir: str, *, player_id: str, day_id: int) -> bool:
    state = load_daily_rewards_state(workdir)
    claims = state.get("claims") if isinstance(state.get("claims"), dict) else {}
    return f"{player_id}:{day_id}" in claims


def _build_cliffhangers(
    *,
    tick: int,
    queues: Dict[str, Any],
    travels: List[Dict[str, Any]],
    quest_rail: Dict[str, Any],
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []

    for b in queues.get("build") if isinstance(queues.get("build"), list) else []:
        if not isinstance(b, dict):
            continue
        rt = int(b.get("ready_tick") or 0)
        if rt <= int(tick):
            continue
        rem = int(rt - tick)
        bname = str(b.get("building") or "building")
        label = _BLD_NAMES.get(bname, bname)
        lvl = int(b.get("level") or 0)
        out.append({
            "kind": "build_finishing",
            "priority": 30 + rem,
            "ticks_remaining": rem,
            "headline": f"{label} Lv{lvl} finishes in ~{rem} ticks",
            "detail": "Production or capacity changes when it completes.",
        })

    for t in queues.get("train") if isinstance(queues.get("train"), list) else []:
        if not isinstance(t, dict):
            continue
        rt = int(t.get("ready_tick") or 0)
        if rt <= int(tick):
            continue
        rem = int(rt - tick)
        unit = str(t.get("unit") or "militia")
        cnt = int(t.get("count") or 0)
        out.append({
            "kind": "train_finishing",
            "priority": 20 + rem,
            "ticks_remaining": rem,
            "headline": f"{cnt}× {unit} arrive in ~{rem} ticks",
            "detail": "Fresh troops unlock stronger raids.",
        })

    for tr in travels if isinstance(travels, list) else []:
        if not isinstance(tr, dict):
            continue
        phase = str(tr.get("phase") or "")
        et = int(tr.get("execute_tick") or tr.get("arrive_tick") or 0)
        if et <= int(tick):
            continue
        rem = int(et - tick)
        typ = str(tr.get("travel_type") or tr.get("event_type") or "")
        if "SCOUT" in typ.upper() or phase == "outbound" and "scout" in str(tr.get("troop_hint") or "").lower():
            headline = f"Scouts arrive in ~{rem} ticks"
            kind = "scout_incoming"
        elif "RAID" in typ.upper() or "BATTLE" in typ.upper() or "RETALIATION" in typ.upper():
            headline = f"Raid arrives in ~{rem} ticks"
            kind = "raid_incoming"
        else:
            headline = f"Troops marching — ~{rem} ticks"
            kind = "march_incoming"
        out.append({
            "kind": kind,
            "priority": 10 + rem,
            "ticks_remaining": rem,
            "headline": headline,
            "detail": "Battle results bring loot or losses — return for the report.",
        })

    if isinstance(quest_rail, dict) and not quest_rail.get("all_complete"):
        prog = quest_rail.get("progress") if isinstance(quest_rail.get("progress"), dict) else {}
        cur = int(prog.get("current") or 0)
        tgt = max(1, int(prog.get("target") or 1))
        if cur > 0 and cur < tgt:
            pct = (cur * 100) // tgt
            if pct >= 50:
                label = str(quest_rail.get("label") or "Quest")
                out.append({
                    "kind": "quest_almost_done",
                    "priority": 50,
                    "ticks_remaining": 0,
                    "headline": f"Quest {pct}% done: {label}",
                    "detail": "Finish it and claim the reward.",
                })
        claimable = quest_rail.get("claimable") if isinstance(quest_rail.get("claimable"), list) else []
        if claimable:
            c0 = claimable[0] if isinstance(claimable[0], dict) else {}
            out.append({
                "kind": "quest_reward_ready",
                "priority": 5,
                "ticks_remaining": 0,
                "headline": f"Reward waiting: {c0.get('label') or 'quest'}",
                "detail": "Claim it before you leave.",
            })

    out.sort(key=lambda x: (int(x.get("priority") or 999), int(x.get("ticks_remaining") or 0)))
    return out[:5]


def _build_daily_block(
    workdir: str,
    *,
    player_id: str,
    tick: int,
    daily_quests: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    cfg = load_world_config(workdir)
    daily_cfg = cfg.get("daily") if isinstance(cfg.get("daily"), dict) else {}
    v2 = bool((daily_cfg or {}).get("v2_enabled", False))
    if not v2:
        return {"enabled": False}

    dq = daily_quests if isinstance(daily_quests, dict) else compute_daily_quests(workdir, player_id=player_id)
    if dq.get("enabled") is False:
        return {"enabled": False}

    day_id_raw = dq.get("day_id")
    day_id = int(day_id_raw) if day_id_raw is not None else day_id_from_tick(workdir, tick=tick)
    summary = dq.get("summary") if isinstance(dq.get("summary"), dict) else {}
    total = int(summary.get("total") or 0)
    done = int(summary.get("done") or 0)
    reward = daily_cfg.get("reward") if isinstance(daily_cfg.get("reward"), dict) else {"wood": 40, "clay": 40}
    claimed = _daily_claimed_today(workdir, player_id=player_id, day_id=day_id)
    ticks_reset = _ticks_until_day_reset(workdir, tick=tick)
    all_done = total > 0 and done >= total

    return {
        "enabled": True,
        "day_id": day_id,
        "ticks_until_reset": ticks_reset,
        "claimed_today": claimed,
        "quests_done": done,
        "quests_total": total,
        "can_claim": bool(all_done and not claimed),
        "reward_preview": {k: int(reward.get(k) or 0) for k in ("wood", "clay", "iron", "food") if int(reward.get(k) or 0) > 0},
        "score_bonus": int(daily_cfg.get("score_bonus") or 0),
        "items": dq.get("items") if isinstance(dq.get("items"), list) else [],
    }


def _build_session_summary(
    *,
    cliffhangers: List[Dict[str, Any]],
    daily: Dict[str, Any],
    quest_rail: Dict[str, Any],
    player_flow: Dict[str, Any],
) -> Dict[str, Any]:
    hooks: List[str] = []
    reasons: List[str] = []

    for ch in cliffhangers[:3]:
        h = str(ch.get("headline") or "")
        if h:
            hooks.append(h)

    if daily.get("enabled"):
        if daily.get("can_claim"):
            hooks.insert(0, "Daily reward is ready — claim it!")
            reasons.append("claim_daily_reward")
        elif not daily.get("claimed_today"):
            rem = int(daily.get("quests_total") or 0) - int(daily.get("quests_done") or 0)
            if rem > 0:
                hooks.append(f"Daily quests: {daily.get('quests_done')}/{daily.get('quests_total')} — {rem} left for reward")
            ticks = int(daily.get("ticks_until_reset") or 0)
            if ticks > 0:
                reasons.append(f"daily_reset_in_{ticks}_ticks")
        if int(daily.get("ticks_until_reset") or 0) > 0:
            hooks.append(f"Day resets in ~{daily.get('ticks_until_reset')} ticks — fresh daily quests")

    nfu = player_flow.get("near_future_unlocks") if isinstance(player_flow.get("near_future_unlocks"), list) else []
    for u in nfu[:2]:
        if isinstance(u, dict) and u.get("label"):
            hooks.append(str(u.get("label")))

    if isinstance(quest_rail, dict) and quest_rail.get("next_preview"):
        reasons.append(f"quest_next:{quest_rail.get('next_preview')}")

    sm = player_flow.get("session_moment") if isinstance(player_flow.get("session_moment"), dict) else {}
    if sm.get("depth_tease"):
        hooks.append(str(sm.get("depth_tease")))

    headline = "Tomorrow awaits…"
    if hooks:
        headline = hooks[0]
    elif daily.get("enabled") and not daily.get("claimed_today"):
        headline = "Finish daily quests and return for the reward"

    return {
        "headline": headline,
        "hooks": hooks[:5],
        "reasons_to_return": reasons[:5],
    }


def build_retention_surface(
    workdir: str,
    *,
    player_id: str,
    tick: int,
    queues: Optional[Dict[str, Any]] = None,
    travels: Optional[List[Dict[str, Any]]] = None,
    quest_rail: Optional[Dict[str, Any]] = None,
    player_flow: Optional[Dict[str, Any]] = None,
    daily_quests: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build read-only retention surface for UI and session-end hooks."""
    q = queues if isinstance(queues, dict) else {}
    tr = travels if isinstance(travels, list) else []
    qr = quest_rail if isinstance(quest_rail, dict) else {}
    pf = player_flow if isinstance(player_flow, dict) else {}

    cliffhangers = _build_cliffhangers(tick=int(tick), queues=q, travels=tr, quest_rail=qr)
    daily = _build_daily_block(workdir, player_id=str(player_id), tick=int(tick), daily_quests=daily_quests)
    session_summary = _build_session_summary(
        cliffhangers=cliffhangers, daily=daily, quest_rail=qr, player_flow=pf,
    )

    return {
        "schema": _SCHEMA,
        "cliffhangers": cliffhangers,
        "primary_cliffhanger": cliffhangers[0] if cliffhangers else None,
        "daily": daily,
        "session_summary": session_summary,
    }
