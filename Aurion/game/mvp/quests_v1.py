"""Quest evaluation (v1) - shared SSOT for Web API + Telegram.

This module is READ-ONLY with respect to world state (no writes).
It derives quest completion from deterministic state files in workdir.

Back-compat contract (v45): each quest item includes:
  - id: str
  - title: str
  - done: bool
  - claimed: bool
  - reward: dict

Additional keys MAY be present and are ignored by older UIs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Canonical building ids differ between quest copy ("farm") and village slots ("crop_field").
_BUILDING_LEVEL_ALIASES: Dict[str, Tuple[str, ...]] = {
    "farm": ("farm", "crop_field"),
    "crop_field": ("crop_field", "farm"),
}


def building_level(buildings: Any, name: str) -> int:
    """Highest level among alias keys (e.g. farm counts crop_field)."""
    b = buildings if isinstance(buildings, dict) else {}
    keys = _BUILDING_LEVEL_ALIASES.get(str(name or ""), (str(name or ""),))
    return max(int(b.get(k) or 0) for k in keys) if keys else 0


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _repo_root() -> Path:
    # game/mvp/quests_v1.py -> repo root is 2 levels up
    return Path(__file__).resolve().parents[2]


def _count_reports_by_schema(
    wd: Path,
    *,
    schema: str,
    player_id: str,
    limit: int = 500,
) -> int:
    # CONTRACT-11 (2026-07-17): this used to re-read the newest 500 report
    # FILES once per counting quest condition (4x per status poll) — the
    # single biggest reason /api/game/status degraded to 36 s on an aged
    # world. Delegates to the signature-keyed slim scan cache; semantics
    # (newest `limit` files by name, schema + player_id match) unchanged.
    from game.mvp.reports_scan_cache_v1 import count_reports_by_schema
    return count_reports_by_schema(str(wd), schema=schema,
                                   player_id=player_id, limit=limit)


def _find_owned_village(villages_doc: Dict[str, Any], *, player_id: str) -> Optional[Tuple[str, Dict[str, Any]]]:
    vs = villages_doc.get("villages") if isinstance(villages_doc, dict) else None
    if not isinstance(vs, dict):
        return None
    pid = str(player_id)
    for vid, v in sorted(vs.items(), key=lambda kv: str(kv[0])):
        if not isinstance(v, dict):
            continue
        if str(v.get("owner_id") or "") == pid:
            return str(vid), v
    return None


def _is_alliance_member(alliances_doc: Dict[str, Any], *, player_id: str) -> bool:
    pid = str(player_id)
    # Prefer member_of mapping (fast), fall back to scanning alliances.
    mo = alliances_doc.get("member_of") if isinstance(alliances_doc, dict) else None
    if isinstance(mo, dict) and str(mo.get(pid) or ""):
        return True
    am = alliances_doc.get("alliances") if isinstance(alliances_doc, dict) else None
    if not isinstance(am, dict):
        return False
    for _tag, a in sorted(am.items(), key=lambda kv: str(kv[0])):
        if not isinstance(a, dict):
            continue
        members = a.get("members")
        if isinstance(members, list) and pid in [str(x) for x in members]:
            return True
        if isinstance(members, dict) and pid in [str(k) for k in members.keys()]:
            return True
    return False


def _player_claimed_quests(players_doc: Dict[str, Any], *, player_id: str) -> List[str]:
    pm = players_doc.get("players") if isinstance(players_doc, dict) else None
    if not isinstance(pm, dict):
        return []
    p = pm.get(str(player_id))
    if not isinstance(p, dict):
        return []
    cq = p.get("claimed_quests")
    if not isinstance(cq, list):
        return []
    out: List[str] = []
    for x in cq:
        if isinstance(x, (str, int)):
            s = str(x)
            if s:
                out.append(s)
    return out


def _player_stats(player_stats_doc: Dict[str, Any], *, player_id: str) -> Dict[str, int]:
    sm = player_stats_doc.get("players") if isinstance(player_stats_doc, dict) else None
    if not isinstance(sm, dict):
        return {"npc_tier1_wins": 0}
    srec = sm.get(str(player_id))
    if not isinstance(srec, dict):
        return {"npc_tier1_wins": 0}
    try:
        return {"npc_tier1_wins": int(srec.get("npc_tier1_wins") or 0)}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"npc_tier1_wins": 0}


def _market_counts(market_doc: Dict[str, Any], *, player_id: str) -> Dict[str, int]:
    offers = market_doc.get("offers") if isinstance(market_doc, dict) else None
    if not isinstance(offers, dict):
        return {"market_created": 0, "market_accepted": 0}
    pid = str(player_id)
    created = 0
    accepted = 0
    for _oid, off in sorted(offers.items(), key=lambda kv: str(kv[0])):
        if not isinstance(off, dict):
            continue
        if str(off.get("creator_id") or "") == pid:
            created += 1
        if str(off.get("taken_by") or "") == pid and str(off.get("status") or "") == "TAKEN":
            accepted += 1
    return {"market_created": int(created), "market_accepted": int(accepted)}


def resolve_player_questline(workdir: str) -> str:
    """Pick questline from world_config vertical_slice (VS1 uses combat-first chain)."""
    try:
        wc = json.loads((Path(workdir) / "world_config.json").read_text(encoding="utf-8"))
        vs = wc.get("vertical_slice") if isinstance(wc, dict) else None
        if isinstance(vs, dict) and vs.get("enabled"):
            return "tutorial_vs1"
    except (OSError, UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
        return "tutorial_v2"
    return "tutorial_v2"


def _load_quest_defs(questline: Optional[str] = None) -> List[Dict[str, Any]]:
    """Load quest definitions from questline file.
    
    Args:
        questline: questline ID (e.g., "tutorial_v2", "tutorial_vs1", "open_beta_v1"). Defaults to "open_beta_v1" for back-compat.
    """
    if questline == "tutorial_v2":
        qpath = _repo_root() / "game" / "content" / "quests" / "tutorial_questline_v2.json"
    elif questline == "tutorial_vs1":
        qpath = _repo_root() / "game" / "content" / "quests" / "tutorial_questline_vs1.json"
    elif questline == "depths_v1":
        # Phase C second beat: the post-tutorial Depths chapter. Same
        # questline_v2 schema; loaded on demand when the tutorial rail is
        # all_complete AND vertical_slice.enabled — see build_quest_rail.
        qpath = _repo_root() / "game" / "content" / "quests" / "depths_chapter_v1.json"
    else:
        # Default to open_beta_v1 for back-compat
        qpath = _repo_root() / "game" / "content" / "quests" / "open_beta_quests_v1.json"
    
    try:
        qdoc = json.loads(qpath.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        return []
    qlines = qdoc.get("questlines") if isinstance(qdoc, dict) else None
    if not isinstance(qlines, dict):
        return []
    out: List[Dict[str, Any]] = []
    
    # If questline specified, load only that questline
    if questline:
        ql = qlines.get(questline)
        if isinstance(ql, dict):
            items = ql.get("quests")
            if isinstance(items, list):
                for it in items:
                    if isinstance(it, dict):
                        out.append(it)
    else:
        # Default behavior: load all questlines (back-compat)
        for _name, ql in sorted(qlines.items(), key=lambda kv: str(kv[0])):
            if not isinstance(ql, dict):
                continue
            items = ql.get("quests")
            if not isinstance(items, list):
                continue
            for it in items:
                if isinstance(it, dict):
                    out.append(it)
    return out


_QUEST_FUN_FLAVOR: Dict[str, Dict[str, str]] = {
    "t2_found_village": {
        "fun_reason": "Found your home — the realm grows from here.",
        "unlock_hint": "Unlocks building and the map.",
        "reward_moment": "Starter food for your first farm.",
    },
    "t2_build_farm": {
        "fun_reason": "Food feeds your army. Without a farm you stall.",
        "unlock_hint": "Steady resource production.",
        "reward_moment": "+50 wood for the next building.",
    },
    "t2_build_warehouse": {
        "fun_reason": "Warehouse holds raid loot safely.",
        "unlock_hint": "More capacity, safer growth.",
        "reward_moment": "+50 clay — ready to spend.",
    },
    "t2_build_barracks": {
        "fun_reason": "Barracks unlock training — no army, no raids.",
        "unlock_hint": "Train your first militia.",
        "reward_moment": "Wood + iron for first units.",
    },
    "t2_train_militia": {
        "fun_reason": "Your army is the sword on the map.",
        "unlock_hint": "Scout and your first NPC raid.",
        "reward_moment": "Food bonus for the next tick.",
    },
    "t2_npc_win": {
        "fun_reason": "First blood — you can beat NPC camps.",
        "unlock_hint": "Loot loop, quest chain, stronger targets.",
        "reward_moment": "Food + iron — feel the win.",
    },
}


def enrich_quest_flavor(quest_item: Dict[str, Any]) -> Dict[str, str]:
    """Read-only quest presentation flavor (does not change goals)."""
    qid = str(quest_item.get("id") or quest_item.get("quest_id") or "")
    out: Dict[str, str] = {}
    for key in ("fun_reason", "unlock_hint", "reward_moment"):
        if quest_item.get(key):
            out[key] = str(quest_item[key])
    fallback = _QUEST_FUN_FLAVOR.get(qid) or {}
    for key in ("fun_reason", "unlock_hint", "reward_moment"):
        if key not in out and fallback.get(key):
            out[key] = str(fallback[key])
    if "reward_moment" not in out:
        rw = quest_item.get("reward") if isinstance(quest_item.get("reward"), dict) else {}
        parts = [f"+{int(v)} {k}" for k, v in sorted(rw.items()) if int(v or 0) > 0]
        if parts:
            out["reward_moment"] = ", ".join(parts)
    return out


def _count_completed_research(wd: Path, v: Any, *, player_id: str) -> int:
    """Research this player has finished, across BOTH stores.

    RESEARCH_START routes by payload shape: with a village_id it writes the
    village-scoped list (village.research_done); with only {tech_id} — the shape
    aurion_web/js doResearchStart sends, and therefore the shape the guided rail
    sends — it writes the LEGACY player-scoped store (game/alpha/research.py).
    Counting only the village list made the quest unsatisfiable by the action the
    UI actually performs. status_cli already projects the legacy *active* record
    for the same reason; this is the completion half of that fix.
    """
    done = v.get("research_done") if isinstance(v, dict) else None
    have = len(done) if isinstance(done, list) else 0
    try:
        from game.alpha.research import get_research_state
        legacy = get_research_state(str(wd), str(player_id))
        completed = legacy.get("completed") if isinstance(legacy, dict) else None
        if isinstance(completed, list):
            seen = {str(x) for x in (done or []) if isinstance(done, list)}
            have += sum(1 for x in completed if str(x) not in seen)
    except (OSError, ValueError, TypeError, KeyError, ImportError) as e:
        _ = e  # legacy store is optional; the village list still counts
    return int(have)


def _count_completed_expeditions(wd: Path, *, player_id: str) -> int:
    """Expeditions this player has actually finished, across BOTH surfaces.

    EXPEDITION_START routes by payload shape (tick_runner.py:8066-8090): the DD
    branch (`dd_mode`) writes items carrying `node_id`/`player_id`, while the
    template branch the Expedition Hall actually uses (expedition.js
    doExpeditionStart -> {expedition_id}) writes items carrying
    `expedition_key`/`owner_id`. Counting only the DD shape made the quest
    unsatisfiable by any real player action. Count both.
    """
    doc = _read_json(wd / "expeditions.json", {"schema": "expeditions_v1", "items": []})
    items = doc.get("items") if isinstance(doc, dict) else []
    if not isinstance(items, list):
        items = []
    pid = str(player_id)
    have = 0
    for exp_item in items:
        if not isinstance(exp_item, dict):
            continue
        if str(exp_item.get("status") or "") != "RESOLVED":
            continue
        owner = str(exp_item.get("player_id") or exp_item.get("owner_id") or "")
        if owner != pid:
            continue
        # A finished run of either surface. Anything else in this file is an
        # in-flight job, not a completed expedition.
        if ("node_id" in exp_item) or ("expedition_key" in exp_item):
            have += 1
    return have


def _compute_progress(
    cond: Dict[str, Any],
    *,
    owned: Optional[Tuple[str, Dict[str, Any]]],
    npc_tier1_wins: int,
    market_created: int,
    market_accepted: int,
    is_alliance_member: bool,
    workdir: Optional[str] = None,
    player_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute progress for a quest condition.
    
    Returns:
        dict with "have" and "need" keys, or None if not applicable
    """
    if not isinstance(cond, dict):
        return {}
    ctype = str(cond.get("type") or "")
    
    if ctype == "VILLAGE_EXISTS":
        return {"have": 1 if owned is not None else 0, "need": 1}
    
    if owned is None:
        # Most quests require a village, return empty progress
        return {}
    
    _vid, v = owned
    b = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
    t = v.get("troops") if isinstance(v.get("troops"), dict) else {}
    
    if ctype == "BUILDING_LEVEL":
        building = str(cond.get("building") or "")
        gte = int(cond.get("gte") or 0)
        have = building_level(b, building)
        return {"have": int(have), "need": int(gte)}
    
    if ctype == "TROOP_COUNT":
        unit = str(cond.get("unit") or "")
        gte = int(cond.get("gte") or 0)
        have = int(t.get(unit, 0) or 0)
        return {"have": int(have), "need": int(gte)}

    if ctype == "RESEARCH_COMPLETED":
        # A finished research node (village.research_done). Read-only.
        gte = int(cond.get("gte") or 0)
        # `wd`/`pid` are bound further down this function; use the parameters.
        if not workdir:
            _rd = v.get("research_done") if isinstance(v.get("research_done"), list) else []
            return {"have": len(_rd), "need": int(gte)}
        return {"have": _count_completed_research(Path(workdir), v,
                                                  player_id=str(player_id or "")),
                "need": int(gte)}

    if ctype == "GEAR_EQUIPPED":
        # Villagers armed with crafted gear (village.militia_gear). Equip does not
        # change troop counts, so TROOP_COUNT of a role unit stays 0 — this gates
        # the craft->equip step. Read-only.
        gte = int(cond.get("gte") or 0)
        mg = v.get("militia_gear") if isinstance(v.get("militia_gear"), dict) else {}
        have = sum(int(x or 0) for x in mg.values())
        return {"have": int(have), "need": int(gte)}

    if ctype == "NPC_WINS":
        tier = int(cond.get("tier") or 0)
        gte = int(cond.get("gte") or 0)
        if tier == 1:
            return {"have": int(npc_tier1_wins), "need": int(gte)}
        return {}
    
    if ctype == "MARKET_CREATED":
        gte = int(cond.get("gte") or 0)
        return {"have": int(market_created), "need": int(gte)}
    
    if ctype == "MARKET_ACCEPTED":
        gte = int(cond.get("gte") or 0)
        return {"have": int(market_accepted), "need": int(gte)}
    
    if ctype == "ALLIANCE_MEMBER":
        return {"have": 1 if is_alliance_member else 0, "need": 1}
    
    if ctype == "LEADERBOARD_ACTION":
        gte = int(cond.get("gte") or 0)
        has_battle_win = int(npc_tier1_wins) >= 1
        has_trade_accept = int(market_accepted) >= 1
        total = int(npc_tier1_wins) + int(market_accepted)
        return {
            "have": int(total),
            "need": int(gte),
            "flags": {
                "battle_win": bool(has_battle_win),
                "trade_accept": bool(has_trade_accept),
            },
        }
    
    # New completion types (Tutorial Questline v2)
    if workdir and player_id:
        wd = Path(workdir)
        pid = str(player_id)



        if ctype == "HERO_SALVAGE_COMPLETED":
            gte = int(cond.get("gte") or 0)
            have = _count_reports_by_schema(wd, schema="salvage_report_v1", player_id=pid)
            return {"have": int(have), "need": int(gte)}

        if ctype == "HERO_SHARD_RECIPE_CRAFTED":
            gte = int(cond.get("gte") or 0)
            have = _count_reports_by_schema(wd, schema="hero_shard_recipe_report_v1", player_id=pid)
            return {"have": int(have), "need": int(gte)}

        if ctype == "SCOUT_COMPLETED":
            # A scout that arrived and brought intel: a SCOUT_REPORT for this
            # player that is not all-dead (no_intel). Read-only.
            gte = int(cond.get("gte") or 0)
            have = 0
            events_path = wd / "events.jsonl"
            if events_path.exists():
                for line in events_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    ev = None
                    try:
                        ev = json.loads(line)
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        ev = None  # Skip malformed line
                    if not isinstance(ev, dict) or str(ev.get("type") or "") != "SCOUT_REPORT":
                        continue
                    p = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
                    if str(p.get("player_id") or "") != pid:
                        continue
                    if not bool(p.get("no_intel")):
                        have += 1
            return {"have": int(have), "need": int(gte)}

        if ctype == "TILES_CLAIMED":
            gte = int(cond.get("gte") or 0)
            tiles_doc = _read_json(wd / "tiles.json", {"schema": "tiles_v0", "owners": {}})
            owners = tiles_doc.get("owners") if isinstance(tiles_doc, dict) else {}
            if not isinstance(owners, dict):
                owners = {}
            have = 0
            for k in sorted(owners.keys()):
                if str(owners.get(k) or "") == pid:
                    have += 1
                    if have >= gte:
                        break
            return {"have": int(have), "need": int(gte)}
        
        if ctype == "THREAT_BELOW":
            lte = int(cond.get("lte") or 0)
            world = _read_json(wd / "world.json", {"schema": "world_v0", "threat": {}})
            threat = world.get("threat") if isinstance(world, dict) else {}
            if not isinstance(threat, dict):
                threat = {}
            by_player = threat.get("by_player") if isinstance(threat, dict) else {}
            if not isinstance(by_player, dict):
                by_player = {}
            have = int(by_player.get(pid) or 0)
            return {"have": int(have), "need": int(lte)}

        if ctype == "THREAT_AT_LEAST":
            gte = int(cond.get("gte") or 0)
            world = _read_json(wd / "world.json", {"schema": "world_v0", "threat": {}})
            threat = world.get("threat") if isinstance(world, dict) else {}
            if not isinstance(threat, dict):
                threat = {}
            by_player = threat.get("by_player") if isinstance(threat, dict) else {}
            if not isinstance(by_player, dict):
                by_player = {}
            have = int(by_player.get(pid) or 0)
            return {"have": int(have), "need": int(gte)}

        if ctype == "DD_EXPEDITION_COMPLETED":
            gte = int(cond.get("gte") or 0)
            # Prefer world.stats if exists
            world = _read_json(wd / "world.json", {"schema": "world_v0", "stats": {}})
            stats = world.get("stats") if isinstance(world, dict) else {}
            if isinstance(stats, dict) and "dd_expeditions_completed_total" in stats:
                have = int(stats.get("dd_expeditions_completed_total") or 0)
            else:
                # Fallback: scan expeditions.json
                have = _count_completed_expeditions(wd, player_id=pid)
            return {"have": int(have), "need": int(gte)}

        if ctype == "KEYS_MINTED":
            gte = int(cond.get("gte") or 0)
            world = _read_json(wd / "world.json", {"schema": "world_v0", "stats": {}})
            stats = world.get("stats") if isinstance(world, dict) else {}
            if not isinstance(stats, dict):
                stats = {}
            have = int(stats.get("keys_minted_total") or 0)
            return {"have": int(have), "need": int(gte)}

        if ctype == "DAILY_CLAIMED":
            gte = int(cond.get("gte") or 0)
            daily_rewards = _read_json(wd / "daily_rewards.json", {"schema": "daily_rewards_v1", "claims": {}})
            claims = daily_rewards.get("claims") if isinstance(daily_rewards, dict) else {}
            if not isinstance(claims, dict):
                claims = {}
            # Count claims for this player
            have = 0
            for claim_key in sorted(claims.keys()):
                if claim_key.startswith(f"{pid}:"):
                    have += 1
            return {"have": int(have), "need": int(gte)}

        if ctype == "CLAIMED_QUESTS":
            gte = int(cond.get("gte") or 0)
            players_doc = _read_json(wd / "players.json", {"schema": "players_v0", "players": {}})
            claimed = _player_claimed_quests(players_doc if isinstance(players_doc, dict) else {}, player_id=pid)
            have = len(claimed)
            return {"have": int(have), "need": int(gte)}

        if ctype == "SEASON_VIEWED":
            gte = int(cond.get("gte") or 0)
            # Count from activity_events.jsonl
            activity_path = wd / "activity_events.jsonl"
            have = 0
            if activity_path.exists():
                for line in activity_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    ev = None
                    try:
                        ev = json.loads(line)
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        ev = None  # Skip malformed line
                    if ev is None or not isinstance(ev, dict):
                        continue
                    if str(ev.get("type") or "") == "UI_SEASON_META_VIEW" and str(ev.get("player_id") or "") == pid:
                        have += 1
            return {"have": int(have), "need": int(gte)}
        
        if ctype == "SEASON_END_STATE_VIEWED":
            gte = int(cond.get("gte") or 0)
            # Count from activity_events.jsonl
            activity_path = wd / "activity_events.jsonl"
            have = 0
            if activity_path.exists():
                for line in activity_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    ev = None
                    try:
                        ev = json.loads(line)
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        ev = None  # Skip malformed line
                    if ev is None or not isinstance(ev, dict):
                        continue
                    if str(ev.get("type") or "") == "UI_SEASON_END_VIEW" and str(ev.get("player_id") or "") == pid:
                        have += 1
            return {"have": int(have), "need": int(gte)}
        
        if ctype == "ALLIANCE_WAR_ACTION":
            gte = int(cond.get("gte") or 0)
            # Count from activity_events.jsonl or alliance_wars.json
            activity_path = wd / "activity_events.jsonl"
            have = 0
            # Check activity events first
            if activity_path.exists():
                for line in activity_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    ev = None
                    try:
                        ev = json.loads(line)
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        ev = None  # Skip malformed line
                    if ev is None or not isinstance(ev, dict):
                        continue
                    ev_type = str(ev.get("type") or "")
                    if ev_type in ("ALLIANCE_WAR_DECLARED", "ALLIANCE_WAR_ACCEPTED", "ALLIANCE_WAR_SURRENDERED"):
                        ev_pid = str(ev.get("player_id") or "")
                        if ev_pid == pid:
                            have += 1
            # Also check alliance_wars.json for war participation
            alliance_wars_doc = _read_json(wd / "alliance_wars.json", {"schema": "alliance_wars_v1", "wars": {}})
            alliances_doc = _read_json(wd / "alliances.json", {"schema": "alliances_v0", "alliances": {}, "member_of": {}})
            member_of = alliances_doc.get("member_of") if isinstance(alliances_doc, dict) else {}
            player_tag = str(member_of.get(pid) or "") if isinstance(member_of, dict) else ""
            if player_tag:
                wars = alliance_wars_doc.get("wars") if isinstance(alliance_wars_doc, dict) else {}
                if isinstance(wars, dict):
                    for _wid, war in sorted(wars.items(), key=lambda kv: str(kv[0])):
                        if not isinstance(war, dict):
                            continue
                        attacker_tag = str(war.get("attacker_tag") or "")
                        defender_tag = str(war.get("defender_tag") or "")
                        if attacker_tag == player_tag or defender_tag == player_tag:
                            have += 1
            return {"have": int(have), "need": int(gte)}
        
        if ctype == "KEYS_SPENT":
            gte = int(cond.get("gte") or 0)
            world = _read_json(wd / "world.json", {"schema": "world_v0", "stats": {}})
            stats = world.get("stats") if isinstance(world, dict) else {}
            if not isinstance(stats, dict):
                stats = {}
            # Check world.stats.keys_spent_total or keys_spent_by_tier
            have = int(stats.get("keys_spent_total") or 0)
            # If by_tier exists, sum it up
            by_tier = stats.get("keys_spent_by_tier")
            if isinstance(by_tier, dict):
                tier_sum = sum(int(by_tier.get(str(k), 0) or 0) for k in range(1, 10))
                if tier_sum > have:
                    have = tier_sum
            return {"have": int(have), "need": int(gte)}
        
        if ctype == "DUNGEON_RUN_COMPLETED":
            gte = int(cond.get("gte") or 0)
            # Phase C additive: optional {"tier": N} filter — restricts progress
            # counting to CLEARED runs on that tier. Aggregate stats can't answer
            # per-tier questions, so when tier_req is set we skip stats and go
            # straight to the runs SSOT.
            tier_req = cond.get("tier")
            try:
                tier_req = int(tier_req) if tier_req is not None else None
            except (ValueError, TypeError):
                tier_req = None
            # Prefer world.stats counters (SSOT, fast) — only when no tier filter
            world = _read_json(wd / "world.json", {"schema": "world_v0", "stats": {}})
            stats = world.get("stats") if isinstance(world, dict) else {}
            if not isinstance(stats, dict):
                stats = {}
            # dungeon_runs_total counts ATTEMPTS (bumped once per resolved room
            # battle, win or lose — dungeon_raid.py:1621), so it must never
            # satisfy a "run completed" quest. dungeon_runs_won_total is bumped
            # iff the run reached CLEARED (regression: clearing room 1 of 3
            # used to complete the quest and strand the run mid-dungeon).
            if tier_req is None:
                have = int(stats.get("dungeon_runs_completed_total") or stats.get("dungeon_runs_won_total") or stats.get("dungeons_completed_total") or 0)
            else:
                have = 0
            
            # Fallback 1: count from dungeon_runs.json (SSOT)
            if have == 0:
                runs_file = wd / "dungeon_runs.json"
                if runs_file.exists():
                    try:
                        runs_doc = json.loads(runs_file.read_text(encoding="utf-8"))
                        runs = runs_doc.get("runs") if isinstance(runs_doc, dict) else {}
                        if not isinstance(runs, dict):
                            runs = {}
                        # Count completed runs (CLEARED) for this player
                        for run_id, run in sorted(runs.items(), key=lambda kv: str(kv[0])):
                            if not isinstance(run, dict):
                                continue
                            run_player_id = str(run.get("player_id") or "")
                            if run_player_id != pid:
                                continue
                            status = str(run.get("status") or "")
                            if status == "CLEARED":
                                if tier_req is not None:
                                    try:
                                        run_tier = int(run.get("dungeon_tier") or 0)
                                    except (ValueError, TypeError):
                                        run_tier = 0
                                    if run_tier != tier_req:
                                        continue
                                have += 1
                                if have >= gte:
                                    break
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        # Explicit error handling: fall through to report scan
                        _ = e  # Acknowledge exception
            
            # Fallback 2: scan reports only if SSOT is not available (bounded, deterministic)
            if have == 0:
                reports_dir = wd / "reports"
                if reports_dir.exists() and reports_dir.is_dir():
                    files = sorted(reports_dir.glob("*.json"))
                    # Bounded scan: last 200 files max (deterministic lexicographic sort)
                    candidates = files[-200:] if len(files) > 200 else files
                    for p in candidates:
                        r = None
                        try:
                            r = json.loads(p.read_text(encoding="utf-8"))
                        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                            # Explicit error handling: skip invalid file
                            _ = e  # Acknowledge exception
                            r = None  # Mark as invalid
                        if r is not None and isinstance(r, dict):
                            # Check if it's a completed dungeon report
                            schema = str(r.get("schema") or "")
                            kind = str(r.get("kind") or "")
                            dungeon_tier = r.get("dungeon_tier")
                            dungeon_room = r.get("dungeon_room")
                            report_player_id = str(r.get("player_id") or r.get("attacker_id") or "")
                            
                            # Include if: kind == "dungeon" OR dungeon_report_v0 OR report_v0 with dungeon_tier and dungeon_room == 3 (completed)
                            is_dungeon = False
                            is_completed = False
                            if kind == "dungeon":
                                is_dungeon = True
                                # Room 3 indicates completion
                                if dungeon_room == 3:
                                    is_completed = True
                            elif schema == "dungeon_report_v0":
                                is_dungeon = True
                                status = str(r.get("status") or "")
                                if status == "COMPLETED" or status == "CLEARED":
                                    is_completed = True
                            elif schema == "report_v0" and (dungeon_tier is not None or dungeon_room is not None):
                                is_dungeon = True
                                if dungeon_room == 3:
                                    is_completed = True
                            
                            if is_dungeon and is_completed and report_player_id == pid:
                                # Phase C4: same tier_req guard the completion
                                # evaluator applies in its reports fallback —
                                # without this the progress bar would show 1/1
                                # while _eval_complete keeps returning False
                                # (progress lies to the player, "why isn't my
                                # T2 clear ticking the T3 quest?").
                                if tier_req is not None:
                                    try:
                                        rep_tier = int(dungeon_tier) if dungeon_tier is not None else 0
                                    except (ValueError, TypeError):
                                        rep_tier = 0
                                    if rep_tier != tier_req:
                                        continue
                                have += 1
                                # Stop early if we found enough
                                if have >= gte:
                                    break
            return {"have": int(have), "need": int(gte)}
    
    return {}


def _eval_complete(
    cond: Dict[str, Any],
    *,
    owned: Optional[Tuple[str, Dict[str, Any]]],
    npc_tier1_wins: int,
    market_created: int,
    market_accepted: int,
    is_alliance_member: bool,
    workdir: Optional[str] = None,
    player_id: Optional[str] = None,
) -> bool:
    if not isinstance(cond, dict):
        return False
    ctype = str(cond.get("type") or "")
    if ctype == "VILLAGE_EXISTS":
        return owned is not None
    if owned is None:
        return False
    _vid, v = owned
    b = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
    t = v.get("troops") if isinstance(v.get("troops"), dict) else {}

    if ctype == "BUILDING_LEVEL":
        building = str(cond.get("building") or "")
        gte = int(cond.get("gte") or 0)
        return building_level(b, building) >= gte

    if ctype == "TROOP_COUNT":
        unit = str(cond.get("unit") or "")
        gte = int(cond.get("gte") or 0)
        return int(t.get(unit, 0) or 0) >= gte

    if ctype == "RESEARCH_COMPLETED":
        gte = int(cond.get("gte") or 0)
        # `wd`/`pid` are bound further down this function; use the parameters.
        if not workdir:
            _rd = v.get("research_done") if isinstance(v.get("research_done"), list) else []
            return len(_rd) >= gte
        return _count_completed_research(
            Path(workdir), v, player_id=str(player_id or "")) >= gte

    if ctype == "GEAR_EQUIPPED":
        gte = int(cond.get("gte") or 0)
        mg = v.get("militia_gear") if isinstance(v.get("militia_gear"), dict) else {}
        return sum(int(x or 0) for x in mg.values()) >= gte

    if ctype == "NPC_WINS":
        tier = int(cond.get("tier") or 0)
        gte = int(cond.get("gte") or 0)
        if tier == 1:
            return int(npc_tier1_wins) >= gte
        return False

    if ctype == "MARKET_CREATED":
        gte = int(cond.get("gte") or 0)
        return int(market_created) >= gte

    if ctype == "MARKET_ACCEPTED":
        gte = int(cond.get("gte") or 0)
        return int(market_accepted) >= gte

    if ctype == "ALLIANCE_MEMBER":
        return bool(is_alliance_member)

    if ctype == "LEADERBOARD_ACTION":
        # KROK 44: player has at least one score-changing action.
        # Rule: battle win OR market accept (both are evidence-based and deterministic).
        gte = int(cond.get("gte") or 0)
        has_battle_win = int(npc_tier1_wins) >= 1
        has_trade_accept = int(market_accepted) >= 1
        total = int(npc_tier1_wins) + int(market_accepted)
        return bool((has_battle_win or has_trade_accept) and total >= gte)

    # New completion types (Tutorial Questline v2)
    if workdir and player_id:
        wd = Path(workdir)
        pid = str(player_id)


        if ctype == "HERO_SALVAGE_COMPLETED":
            gte = int(cond.get("gte") or 0)
            have = _count_reports_by_schema(wd, schema="salvage_report_v1", player_id=pid)
            return bool(int(have) >= int(gte))

        if ctype == "HERO_SHARD_RECIPE_CRAFTED":
            gte = int(cond.get("gte") or 0)
            have = _count_reports_by_schema(wd, schema="hero_shard_recipe_report_v1", player_id=pid)
            return bool(int(have) >= int(gte))

        if ctype == "SCOUT_COMPLETED":
            gte = int(cond.get("gte") or 0)
            have = 0
            events_path = wd / "events.jsonl"
            if events_path.exists():
                for line in events_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    ev = None
                    try:
                        ev = json.loads(line)
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        ev = None  # Skip malformed line
                    if not isinstance(ev, dict) or str(ev.get("type") or "") != "SCOUT_REPORT":
                        continue
                    p = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
                    if str(p.get("player_id") or "") != pid:
                        continue
                    if not bool(p.get("no_intel")):
                        have += 1
            return bool(int(have) >= int(gte))

        if ctype == "TILES_CLAIMED":
            gte = int(cond.get("gte") or 0)
            tiles_doc = _read_json(wd / "tiles.json", {"schema": "tiles_v0", "owners": {}})
            owners = tiles_doc.get("owners") if isinstance(tiles_doc, dict) else {}
            if not isinstance(owners, dict):
                owners = {}
            have = 0
            for k in sorted(owners.keys()):
                if str(owners.get(k) or "") == pid:
                    have += 1
                    if have >= gte:
                        break
            return bool(have >= gte)

        if ctype == "THREAT_BELOW":
            lte = int(cond.get("lte") or 0)
            world = _read_json(wd / "world.json", {"schema": "world_v0", "threat": {}})
            threat = world.get("threat") if isinstance(world, dict) else {}
            if not isinstance(threat, dict):
                threat = {}
            by_player = threat.get("by_player") if isinstance(threat, dict) else {}
            if not isinstance(by_player, dict):
                by_player = {}
            have = int(by_player.get(pid) or 0)
            return bool(have <= lte)

        if ctype == "THREAT_AT_LEAST":
            gte = int(cond.get("gte") or 0)
            world = _read_json(wd / "world.json", {"schema": "world_v0", "threat": {}})
            threat = world.get("threat") if isinstance(world, dict) else {}
            if not isinstance(threat, dict):
                threat = {}
            by_player = threat.get("by_player") if isinstance(threat, dict) else {}
            if not isinstance(by_player, dict):
                by_player = {}
            have = int(by_player.get(pid) or 0)
            return bool(have >= gte)

        if ctype == "DD_EXPEDITION_COMPLETED":
            gte = int(cond.get("gte") or 0)
            world = _read_json(wd / "world.json", {"schema": "world_v0", "stats": {}})
            stats = world.get("stats") if isinstance(world, dict) else {}
            if isinstance(stats, dict) and "dd_expeditions_completed_total" in stats:
                have = int(stats.get("dd_expeditions_completed_total") or 0)
            else:
                have = _count_completed_expeditions(wd, player_id=pid)
            return bool(have >= gte)

        if ctype == "KEYS_MINTED":
            gte = int(cond.get("gte") or 0)
            world = _read_json(wd / "world.json", {"schema": "world_v0", "stats": {}})
            stats = world.get("stats") if isinstance(world, dict) else {}
            if not isinstance(stats, dict):
                stats = {}
            have = int(stats.get("keys_minted_total") or 0)
            return bool(have >= gte)

        if ctype == "DAILY_CLAIMED":
            gte = int(cond.get("gte") or 0)
            daily_rewards = _read_json(wd / "daily_rewards.json", {"schema": "daily_rewards_v1", "claims": {}})
            claims = daily_rewards.get("claims") if isinstance(daily_rewards, dict) else {}
            if not isinstance(claims, dict):
                claims = {}
            have = 0
            for claim_key in sorted(claims.keys()):
                if claim_key.startswith(f"{pid}:"):
                    have += 1
                    if have >= gte:
                        break
            return bool(have >= gte)

        if ctype == "CLAIMED_QUESTS":
            gte = int(cond.get("gte") or 0)
            players_doc = _read_json(wd / "players.json", {"schema": "players_v0", "players": {}})
            claimed = _player_claimed_quests(players_doc if isinstance(players_doc, dict) else {}, player_id=pid)
            have = len(claimed)
            return bool(have >= gte)

        if ctype == "SEASON_VIEWED":
            gte = int(cond.get("gte") or 0)
            activity_path = wd / "activity_events.jsonl"
            have = 0
            if activity_path.exists():
                for line in activity_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    ev = None
                    try:
                        ev = json.loads(line)
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        ev = None
                    if ev is None or not isinstance(ev, dict):
                        continue
                    if str(ev.get("type") or "") == "UI_SEASON_META_VIEW" and str(ev.get("player_id") or "") == pid:
                        have += 1
                        if have >= gte:
                            break
            return bool(have >= gte)

        if ctype == "SEASON_END_STATE_VIEWED":
            gte = int(cond.get("gte") or 0)
            activity_path = wd / "activity_events.jsonl"
            have = 0
            if activity_path.exists():
                for line in activity_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    ev = None
                    try:
                        ev = json.loads(line)
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        ev = None
                    if ev is None or not isinstance(ev, dict):
                        continue
                    if str(ev.get("type") or "") == "UI_SEASON_END_VIEW" and str(ev.get("player_id") or "") == pid:
                        have += 1
                        if have >= gte:
                            break
            return bool(have >= gte)

        if ctype == "ALLIANCE_WAR_ACTION":
            gte = int(cond.get("gte") or 0)
            activity_path = wd / "activity_events.jsonl"
            have = 0
            if activity_path.exists():
                for line in activity_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    ev = None
                    try:
                        ev = json.loads(line)
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        ev = None
                    if ev is None or not isinstance(ev, dict):
                        continue
                    ev_type = str(ev.get("type") or "")
                    if ev_type in ("ALLIANCE_WAR_DECLARED", "ALLIANCE_WAR_ACCEPTED", "ALLIANCE_WAR_SURRENDERED"):
                        if str(ev.get("player_id") or "") == pid:
                            have += 1
                            if have >= gte:
                                break
            if have < gte:
                alliance_wars_doc = _read_json(wd / "alliance_wars.json", {"schema": "alliance_wars_v1", "wars": {}})
                alliances_doc = _read_json(wd / "alliances.json", {"schema": "alliances_v0", "alliances": {}, "member_of": {}})
                member_of = alliances_doc.get("member_of") if isinstance(alliances_doc, dict) else {}
                player_tag = str(member_of.get(pid) or "") if isinstance(member_of, dict) else ""
                if player_tag:
                    wars = alliance_wars_doc.get("wars") if isinstance(alliance_wars_doc, dict) else {}
                    if isinstance(wars, dict):
                        for _wid, war in sorted(wars.items(), key=lambda kv: str(kv[0])):
                            if not isinstance(war, dict):
                                continue
                            attacker_tag = str(war.get("attacker_tag") or "")
                            defender_tag = str(war.get("defender_tag") or "")
                            if attacker_tag == player_tag or defender_tag == player_tag:
                                have += 1
                                if have >= gte:
                                    break
            return bool(have >= gte)

        if ctype == "KEYS_SPENT":
            gte = int(cond.get("gte") or 0)
            world = _read_json(wd / "world.json", {"schema": "world_v0", "stats": {}})
            stats = world.get("stats") if isinstance(world, dict) else {}
            if not isinstance(stats, dict):
                stats = {}
            have = int(stats.get("keys_spent_total") or 0)
            by_tier = stats.get("keys_spent_by_tier")
            if isinstance(by_tier, dict):
                tier_sum = sum(int(by_tier.get(str(k), 0) or 0) for k in range(1, 10))
                if tier_sum > have:
                    have = tier_sum
            return bool(have >= gte)

        if ctype == "DUNGEON_RUN_COMPLETED":
            gte = int(cond.get("gte") or 0)
            # Phase C additive: optional {"tier": N} filter — restricts counting
            # to CLEARED runs on that tier. When absent, behavior is unchanged
            # (any-tier completion) so tutorial_vs1 and open_beta questlines
            # stay identical.
            tier_req = cond.get("tier")
            try:
                tier_req = int(tier_req) if tier_req is not None else None
            except (ValueError, TypeError):
                tier_req = None
            world = _read_json(wd / "world.json", {"schema": "world_v0", "stats": {}})
            stats = world.get("stats") if isinstance(world, dict) else {}
            if not isinstance(stats, dict):
                stats = {}
            # The stats counter is aggregate (all tiers), so use it only when
            # the quest doesn't restrict tier — otherwise scan for the tier.
            if tier_req is None:
                # dungeon_runs_total counts ATTEMPTS (bumped once per resolved room
                # battle, win or lose — dungeon_raid.py:1621), so it must never
                # satisfy a "run completed" quest. dungeon_runs_won_total is bumped
                # iff the run reached CLEARED (regression: clearing room 1 of 3
                # used to complete the quest and strand the run mid-dungeon).
                have = int(stats.get("dungeon_runs_completed_total") or stats.get("dungeon_runs_won_total") or stats.get("dungeons_completed_total") or 0)
            else:
                have = 0
            # Fallback 1 (same as the progress evaluator above): CLEARED runs in
            # dungeon_runs.json are the run-state SSOT; reports are a weaker,
            # bounded heuristic and stay as the last resort.
            if have == 0:
                runs_file = wd / "dungeon_runs.json"
                if runs_file.exists():
                    try:
                        runs_doc = json.loads(runs_file.read_text(encoding="utf-8"))
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                        runs_doc = None
                    runs = runs_doc.get("runs") if isinstance(runs_doc, dict) else {}
                    if not isinstance(runs, dict):
                        runs = {}
                    for _rid, run in sorted(runs.items(), key=lambda kv: str(kv[0])):
                        if not (isinstance(run, dict)
                                and str(run.get("player_id") or "") == pid
                                and str(run.get("status") or "") == "CLEARED"):
                            continue
                        if tier_req is not None:
                            try:
                                run_tier = int(run.get("dungeon_tier") or 0)
                            except (ValueError, TypeError):
                                run_tier = 0
                            if run_tier != tier_req:
                                continue
                        have += 1
                        if have >= gte:
                            break
            if have == 0:
                reports_dir = wd / "reports"
                if reports_dir.exists() and reports_dir.is_dir():
                    files = sorted(reports_dir.glob("*.json"))
                    candidates = files[-200:] if len(files) > 200 else files
                    for rp in candidates:
                        r = None
                        try:
                            r = json.loads(rp.read_text(encoding="utf-8"))
                        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                            r = None
                        if r is None or not isinstance(r, dict):
                            continue
                        schema = str(r.get("schema") or "")
                        kind = str(r.get("kind") or "")
                        dungeon_tier = r.get("dungeon_tier")
                        dungeon_room = r.get("dungeon_room")
                        report_player_id = str(r.get("player_id") or r.get("attacker_id") or "")
                        is_dungeon = False
                        is_completed = False
                        if kind == "dungeon":
                            is_dungeon = True
                            if dungeon_room == 3:
                                is_completed = True
                        elif schema == "dungeon_report_v0":
                            is_dungeon = True
                            status = str(r.get("status") or "")
                            if status == "COMPLETED" or status == "CLEARED":
                                is_completed = True
                        elif schema == "report_v0" and (dungeon_tier is not None or dungeon_room is not None):
                            is_dungeon = True
                            if dungeon_room == 3:
                                is_completed = True
                        if is_dungeon and is_completed and report_player_id == pid:
                            if tier_req is not None:
                                try:
                                    rep_tier = int(dungeon_tier) if dungeon_tier is not None else 0
                                except (ValueError, TypeError):
                                    rep_tier = 0
                                if rep_tier != tier_req:
                                    continue
                            have += 1
                            if have >= gte:
                                break
            return bool(have >= gte)
    return False


def compute_player_quests(workdir: str, *, player_id: str, questline: Optional[str] = None,
                          apply_latch: bool = True) -> Dict[str, Any]:
    """Compute quest list for a player.

    Inputs:
      workdir: path to a game workdir
      player_id: player identifier
      apply_latch: OR the persisted tutorial-completion latch into `done` (B7). Default True so every
        reader sees a completed tutorial step as done even if its live condition later regressed
        (e.g. an expedition drained the militia). The tick-side latch writer passes False to read the
        pure LIVE completion.

    Output:
      dict with keys:
        - ok: bool
        - player_id: str
        - progress: dict (counters)
        - quests: list[dict]
        - active_quest_id: Optional[str]
    """
    pid = str(player_id or "").strip()
    if not pid:
        return {"ok": False, "error": "missing_player_id"}

    wd = Path(workdir)
    vdoc = _read_json(wd / "villages.json", {"schema": "villages_v0", "villages": {}})
    pdoc = _read_json(wd / "players.json", {"schema": "players_v0", "players": {}})
    sdoc = _read_json(wd / "player_stats.json", {"schema": "player_stats_v0", "players": {}})
    mdoc = _read_json(wd / "market.json", {"schema": "market_v0", "seq": 1, "offers": {}})
    adoc = _read_json(wd / "alliances.json", {"schema": "alliances_v0", "alliances": {}, "member_of": {}})

    owned = _find_owned_village(vdoc if isinstance(vdoc, dict) else {}, player_id=pid)
    claimed = _player_claimed_quests(pdoc if isinstance(pdoc, dict) else {}, player_id=pid)

    # B7 latch: a completed tutorial step stays done even if its live condition later regresses (e.g.
    # an expedition drains the militia below the "Train 3 militia" gate). Only tutorial questlines
    # latch; living midgame goals stay live.
    latched: set = set()
    if apply_latch and str(questline or "") in ("tutorial_vs1", "tutorial_v2"):
        try:
            from game.mvp.quest_latch_v1 import latched_quest_ids
            latched = latched_quest_ids(str(workdir), pid)
        except (ImportError, OSError, ValueError, TypeError):
            latched = set()

    stats = _player_stats(sdoc if isinstance(sdoc, dict) else {}, player_id=pid)
    mk = _market_counts(mdoc if isinstance(mdoc, dict) else {}, player_id=pid)
    is_member = _is_alliance_member(adoc if isinstance(adoc, dict) else {}, player_id=pid)

    npc_tier1_wins = int(stats.get("npc_tier1_wins") or 0)
    market_created = int(mk.get("market_created") or 0)
    market_accepted = int(mk.get("market_accepted") or 0)

    qdefs = _load_quest_defs(questline=questline)
    quests: List[Dict[str, Any]] = []
    active_quest_id: Optional[str] = None

    for it in qdefs:
        qid = str(it.get("id") or "")
        title = str(it.get("title") or qid)
        description = str(it.get("description") or "")
        reward = it.get("reward") if isinstance(it.get("reward"), dict) else {}
        cta = it.get("cta") if isinstance(it.get("cta"), dict) else {}
        cond = it.get("complete_when") if isinstance(it.get("complete_when"), dict) else {}
        done = _eval_complete(
            cond,
            owned=owned,
            npc_tier1_wins=npc_tier1_wins,
            market_created=market_created,
            market_accepted=market_accepted,
            is_alliance_member=is_member,
            workdir=str(workdir),
            player_id=pid,
        )
        if not done and qid in latched:
            done = True  # B7 latch: once learned, a tutorial step never re-opens on live regression

        # Compute progress for enrichment
        progress = _compute_progress(
            cond,
            owned=owned,
            npc_tier1_wins=npc_tier1_wins,
            market_created=market_created,
            market_accepted=market_accepted,
            is_alliance_member=is_member,
            workdir=str(workdir),
            player_id=pid,
        )

        item = {
            # Back-compat aliases: some clients used quest_id.
            "id": qid,
            "quest_id": qid,
            "title": title,
            "done": bool(done),
            "claimed": (qid in claimed),
            "reward": reward,
            # extra (safe)
            "complete_when": cond,
        }
        # Add description if present (additive)
        if description:
            item["description"] = description
        # Add cta if present (additive)
        if cta:
            item["cta"] = cta
        # Add progress if available (additive, safe for older clients)
        if progress:
            item["progress"] = progress
        flavor = enrich_quest_flavor({**it, **item})
        if flavor:
            item.update(flavor)
        quests.append(item)

        if active_quest_id is None and (not item["done"]) and (not item["claimed"]):
            active_quest_id = qid

    result = {
        "ok": True,
        "player_id": pid,
        "progress": {
            "npc_tier1_wins": int(npc_tier1_wins),
            "market_created": int(market_created),
            "market_accepted": int(market_accepted),
            "alliance_member": bool(is_member),
        },
        "quests": quests,
        "active_quest_id": active_quest_id,
    }
    # Add questline_id if specified (additive)
    if questline:
        result["questline_id"] = str(questline)

    return result


def build_quest_rail(workdir: str, *, player_id: str, questline: str = "tutorial_v2") -> Dict[str, Any]:
    """Compact READ-ONLY quest rail for the player flow (v649): active objective + progress + reward
    + next objective preview.

    Derived from compute_player_quests, whose progress/completion come from REAL world state
    (complete_when conditions) and whose claims are reward-once (players.claimed_quests). Projection
    only: it does NOT advance quests on UI clicks and does NOT credit rewards.
    """
    res = compute_player_quests(workdir, player_id=player_id, questline=questline)
    if not isinstance(res, dict) or not res.get("ok", True):
        return {}
    quests = res.get("quests") if isinstance(res.get("quests"), list) else []
    if not quests:
        return {}

    def _done(q: Dict[str, Any]) -> bool:
        return bool(q.get("done") or q.get("completed"))

    active_id = res.get("active_quest_id")
    active = next((q for q in quests if isinstance(q, dict) and q.get("id") == active_id), None)
    if active is None:
        active = next((q for q in quests if isinstance(q, dict) and not _done(q) and not q.get("claimed")), None)
    if active is None:
        # All quests complete — STILL carry first_combat_done. player_flow reads it to keep the
        # anti-farm gate ON; dropping it here made the board regress to "Send your first raid"
        # with first-timer copy once the chain was finished. The NPC_WINS milestone is done at
        # all-complete; derive it (rather than hardcode True) so questlines without a combat
        # quest correctly report False.
        _first_combat_done = any(
            isinstance(q, dict)
            and str((q.get("complete_when") or {}).get("type") or "") == "NPC_WINS"
            and bool(q.get("done") or q.get("completed"))
            for q in quests
        )
        return {"schema": "quest_rail_v1", "all_complete": True, "first_combat_done": _first_combat_done}

    idx = quests.index(active)
    nxt = next((q for q in quests[idx + 1:] if isinstance(q, dict)), None)
    prog = active.get("progress") if isinstance(active.get("progress"), dict) else {}
    try:
        cur = int(prog.get("have") or prog.get("current") or 0)
        tgt = int(prog.get("need") or prog.get("target") or 1)
    except (TypeError, ValueError):
        cur, tgt = 0, 1

    # Done-but-unclaimed quests anywhere in the chain — the player_flow surfaces these as a 🎁 claim
    # action so collecting rewards is part of the loop (not just the single active quest).
    claimable: List[Dict[str, Any]] = []
    first_combat_done = False
    for q in quests:
        if not isinstance(q, dict):
            continue
        cw = q.get("complete_when") if isinstance(q.get("complete_when"), dict) else {}
        if str(cw.get("type") or "") == "NPC_WINS" and _done(q):
            # The first-hour combat milestone is reached -> the flow stops farming the cleared camp.
            first_combat_done = True
        if _done(q) and not q.get("claimed"):
            rw = q.get("reward") if isinstance(q.get("reward"), dict) else {}
            if sum(int(v or 0) for v in rw.values()) > 0:
                claimable.append({"id": q.get("id"),
                                  "label": q.get("title") or q.get("label") or q.get("id"),
                                  "reward": rw})

    return {
        "schema": "quest_rail_v1",
        "active_id": active.get("id"),
        "label": active.get("title") or active.get("label") or active.get("id"),
        "description": active.get("description"),
        "cta": active.get("cta") if isinstance(active.get("cta"), dict) else {},
        "progress": {"current": cur, "target": max(1, tgt)},
        "reward": active.get("reward") if isinstance(active.get("reward"), dict) else {},
        "done": _done(active),
        "claimed": bool(active.get("claimed")),
        "claimable": claimable[:5],
        "first_combat_done": first_combat_done,
        "next_preview": (nxt.get("title") or nxt.get("id")) if isinstance(nxt, dict) else None,
        "next_preview_id": nxt.get("id") if isinstance(nxt, dict) else None,
    }