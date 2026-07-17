"""Content arc v1 — three-act pacing for first 2–3 hours (read-only)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional


_SCHEMA = "content_arc_v1"


def _quest_act(quest_id: str) -> int:
    qid = str(quest_id or "")
    act1 = {
        "t2_found_village", "t2_build_farm", "t2_build_warehouse", "t2_build_barracks",
        "t2_train_militia", "t2_npc_win", "t2_claim_quest_reward",
    }
    act3 = {
        "t2_salvage_hero_gear", "t2_craft_from_shards", "t2_join_alliance",
        "t2_alliance_war_action", "t2_view_season", "t2_claim_daily", "t2_view_season_end",
    }
    if qid in act1:
        return 1
    if qid in act3:
        return 3
    return 2


def _resolve_act(
    *,
    session_phase: str,
    raids_won: int,
    tiles_claimed: int,
    first_combat_done: bool,
    dungeon_done: bool,
) -> int:
    if session_phase in ("arrival", "first_scout", "first_raid_choice", "first_victory"):
        return 1
    if raids_won < 2 and not first_combat_done:
        return 1
    if dungeon_done or tiles_claimed >= 5 or raids_won >= 4:
        return 3
    return 2


def build_content_arc(
    *,
    session_phase: str = "",
    quest_rail: Optional[Dict[str, Any]] = None,
    player_feed: Optional[List[Dict[str, Any]]] = None,
    tiles_claimed: int = 0,
    wins_durable: int = 0,
) -> Dict[str, Any]:
    qr = quest_rail if isinstance(quest_rail, dict) else {}
    feed = player_feed if isinstance(player_feed, list) else []

    raids_won = 0
    dungeon_done = False
    for it in feed:
        if not isinstance(it, dict):
            continue
        if it.get("kind") == "RAID_RESULT":
            co = it.get("combat_outcome") if isinstance(it.get("combat_outcome"), dict) else {}
            if str(co.get("verdict") or "") == "Victory":
                raids_won += 1
        if str(it.get("kind") or "") == "DUNGEON_RESULT":
            dungeon_done = True
    # CONTRACT std.4 (2026-07-17): the feed is a ROLLING window — a victory
    # that scrolled out made raids_won revert to 0 (playtester iter-2,
    # blocks-loop finding 2) and the act could regress. Never report fewer
    # wins than the durable player_stats.json counter the caller passes in.
    raids_won = max(raids_won, int(wins_durable or 0))

    first_combat = bool(qr.get("first_combat_done"))
    act = _resolve_act(
        session_phase=str(session_phase or ""),
        raids_won=raids_won,
        tiles_claimed=int(tiles_claimed or 0),
        first_combat_done=first_combat,
        dungeon_done=dungeon_done,
    )

    active_id = str(qr.get("active_id") or "")
    quest_act = _quest_act(active_id) if active_id else act

    acts_meta = {
        1: {
            "id": "act_1_strike",
            "title": "Act I — First strike",
            "headline": "Scout, strike, claim loot",
            "focus": ["scout", "raid", "first_blood"],
            "suppress": ["market", "alliance", "season_meta"],
        },
        2: {
            "id": "act_2_expand",
            "title": "Act II — Territory and pressure",
            "headline": "Expand the map, hold the threat line, find dungeons",
            "focus": ["claim_tiles", "threat", "dungeon"],
            "suppress": [],
        },
        3: {
            "id": "act_3_depth",
            "title": "Act III — Depth",
            "headline": "Loot chain, craft, alliance, season",
            "focus": ["salvage", "craft", "alliance", "market"],
            "suppress": [],
        },
    }
    meta = acts_meta.get(act, acts_meta[2])

    return {
        "schema": _SCHEMA,
        "act": act,
        "act_id": meta["id"],
        "title": meta["title"],
        "headline": meta["headline"],
        "focus": meta["focus"],
        "suppress_ui": meta["suppress"] if act < 3 else [],
        "active_quest_act": quest_act,
        "stats": {
            "raids_won": raids_won,
            "tiles_claimed": int(tiles_claimed or 0),
            "first_combat_done": first_combat,
        },
        "next_act_tease": acts_meta.get(act + 1, {}).get("headline") if act < 3 else None,
    }
