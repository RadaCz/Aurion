"""Season Objectives v1 - server-side computed objectives tracking.

This module computes season-wide objectives based on existing SSOT counters:
- world.stats (aggregate counters)
- player_stats.json (per-player stats)
- wars.json and alliance_wars.json (war counts)
- market journals (trade_events.jsonl)
- villages.json (village counts)

Output schema:
{
  "schema": "season_objectives_v1",
  "tick": <int>,
  "season_id": <str|null>,
  "objectives": [
    {"id": "objective_id", "title": "Objective", "desc": "Description", "have": <int>, "need": <int>, "done": <bool>, "weight": <int>},
    {"id": "next_objective", "title": "Next objective"}
  ],
  "score": <int>,
  "breakdown": {"objective_id": 0}
}

This is READ-ONLY with respect to world state (no writes).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _count_market_trades_from_journal(workdir: str) -> int:
    """Count total market trades from trade_events.jsonl (TAKEN offers)."""
    wd = Path(workdir)
    trade_events = wd / "trade_events.jsonl"
    if not trade_events.exists():
        return 0
    count = 0
    for ln in trade_events.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        ev = None
        try:
            ev = json.loads(ln)
        except (ValueError, TypeError, json.JSONDecodeError) as e:
            # Skip malformed JSON lines
            _ = e
        if ev is None or not isinstance(ev, dict):
            continue
        # Count TRADE_ACCEPT_REQUEST as a trade
        if str(ev.get("type") or "") == "TRADE_ACCEPT_REQUEST":
            count += 1
    return int(count)


def _count_market_trades_from_market_json(workdir: str) -> int:
    """Count TAKEN offers from market.json as fallback."""
    wd = Path(workdir)
    mdoc = _read_json(wd / "market.json", {"schema": "market_v0", "seq": 1, "offers": {}})
    offers = mdoc.get("offers") if isinstance(mdoc, dict) else {}
    if not isinstance(offers, dict):
        return 0
    count = 0
    for _oid, off in sorted(offers.items(), key=lambda kv: str(kv[0])):
        if not isinstance(off, dict):
            continue
        if str(off.get("status") or "") == "TAKEN":
            count += 1
    return int(count)


def compute_season_objectives(workdir: str) -> Dict[str, Any]:
    """Compute season objectives from SSOT counters.

    Args:
        workdir: path to a game workdir

    Returns:
        dict with schema season_objectives_v1
    """
    wd = Path(workdir)

    # Load world.json
    world = _read_json(wd / "world.json", {"schema": "world_v0", "tick": 0, "stats": {}})
    tick = int(world.get("tick") or 0)
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    season_id = str(season.get("season_id") or "") if season else None
    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if not isinstance(stats, dict):
        stats = {}

    # Load villages.json for village counts
    villages_doc = _read_json(wd / "villages.json", {"schema": "villages_v0", "villages": {}})
    villages = villages_doc.get("villages") if isinstance(villages_doc, dict) else {}
    if not isinstance(villages, dict):
        villages = {}
    # Count non-NPC villages
    villages_total = 0
    for _vid, v in sorted(villages.items(), key=lambda kv: str(kv[0])):
        if not isinstance(v, dict):
            continue
        vid = str(_vid)
        # Skip NPC villages
        if vid.startswith("npc_"):
            continue
        villages_total += 1

    # Load player_stats.json for NPC wins
    player_stats_doc = _read_json(wd / "player_stats.json", {"schema": "player_stats_v0", "players": {}})
    players_stats = player_stats_doc.get("players") if isinstance(player_stats_doc, dict) else {}
    if not isinstance(players_stats, dict):
        players_stats = {}
    npc_tier1_wins_total = 0
    for _pid, pstats in sorted(players_stats.items(), key=lambda kv: str(kv[0])):
        if not isinstance(pstats, dict):
            continue
        npc_tier1_wins_total += int(pstats.get("npc_tier1_wins") or 0)

    # Fallback to world.stats if available
    if "npc_tier1_wins_total" in stats:
        npc_tier1_wins_total = int(stats.get("npc_tier1_wins_total") or npc_tier1_wins_total)

    # Load wars.json
    wars_doc = _read_json(wd / "wars.json", {"schema": "wars_v1", "wars": {}})
    wars = wars_doc.get("wars") if isinstance(wars_doc, dict) else {}
    if not isinstance(wars, dict):
        wars = {}
    wars_declared_total = 0
    wars_accepted_total = 0
    for _wid, w in sorted(wars.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        status = str(w.get("status") or "")
        if status in ("declared", "active", "ended"):
            wars_declared_total += 1
        if status in ("active", "ended"):
            wars_accepted_total += 1

    # Fallback to world.stats if available
    if "wars_declared_total" in stats:
        wars_declared_total = int(stats.get("wars_declared_total") or wars_declared_total)
    if "wars_accepted_total" in stats:
        wars_accepted_total = int(stats.get("wars_accepted_total") or wars_accepted_total)

    # Load alliance_wars.json
    alliance_wars_doc = _read_json(wd / "alliance_wars.json", {"schema": "alliance_wars_v1", "wars": {}})
    alliance_wars = alliance_wars_doc.get("wars") if isinstance(alliance_wars_doc, dict) else {}
    if not isinstance(alliance_wars, dict):
        alliance_wars = {}
    alliance_wars_declared_total = 0
    alliance_wars_accepted_total = 0
    alliance_wars_surrendered_total = 0
    for _wid, w in sorted(alliance_wars.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        status = str(w.get("status") or "")
        if status in ("declared", "active", "ended", "surrendered"):
            alliance_wars_declared_total += 1
        if status in ("active", "ended", "surrendered"):
            alliance_wars_accepted_total += 1
        if status == "surrendered":
            alliance_wars_surrendered_total += 1

    # Market trades: prefer journal, fallback to market.json
    market_trades_total = _count_market_trades_from_journal(str(workdir))
    if market_trades_total == 0:
        market_trades_total = _count_market_trades_from_market_json(str(workdir))

    # Keys (if present in world.stats)
    keys_minted_total = int(stats.get("keys_minted_total") or 0)
    keys_spent_total = int(stats.get("keys_spent_total") or 0)

    # Define objectives with weights
    objectives: List[Dict[str, Any]] = []

    # Objective 1: NPC Tier 1 Wins
    obj1_need = 100
    obj1_have = npc_tier1_wins_total
    objectives.append({
        "id": "obj_npc_tier1_wins",
        "title": "NPC Tier 1 Wins",
        "desc": f"Win {obj1_need} NPC tier 1 battles",
        "have": int(obj1_have),
        "need": int(obj1_need),
        "done": bool(obj1_have >= obj1_need),
        "weight": 10,
    })

    # Objective 2: Market Trades
    obj2_need = 50
    obj2_have = market_trades_total
    objectives.append({
        "id": "obj_market_trades",
        "title": "Market Trades",
        "desc": f"Complete {obj2_need} market trades",
        "have": int(obj2_have),
        "need": int(obj2_need),
        "done": bool(obj2_have >= obj2_need),
        "weight": 8,
    })

    # Objective 3: Wars Declared
    obj3_need = 10
    obj3_have = wars_declared_total
    objectives.append({
        "id": "obj_wars_declared",
        "title": "Wars Declared",
        "desc": f"Declare {obj3_need} wars",
        "have": int(obj3_have),
        "need": int(obj3_need),
        "done": bool(obj3_have >= obj3_need),
        "weight": 5,
    })

    # Objective 4: Wars Accepted
    obj4_need = 5
    obj4_have = wars_accepted_total
    objectives.append({
        "id": "obj_wars_accepted",
        "title": "Wars Accepted",
        "desc": f"Accept {obj4_need} wars",
        "have": int(obj4_have),
        "need": int(obj4_need),
        "done": bool(obj4_have >= obj4_need),
        "weight": 7,
    })

    # Objective 5: Alliance Wars Declared
    obj5_need = 5
    obj5_have = alliance_wars_declared_total
    objectives.append({
        "id": "obj_alliance_wars_declared",
        "title": "Alliance Wars Declared",
        "desc": f"Declare {obj5_need} alliance wars",
        "have": int(obj5_have),
        "need": int(obj5_need),
        "done": bool(obj5_have >= obj5_need),
        "weight": 6,
    })

    # Objective 6: Alliance Wars Accepted
    obj6_need = 3
    obj6_have = alliance_wars_accepted_total
    objectives.append({
        "id": "obj_alliance_wars_accepted",
        "title": "Alliance Wars Accepted",
        "desc": f"Accept {obj6_need} alliance wars",
        "have": int(obj6_have),
        "need": int(obj6_need),
        "done": bool(obj6_have >= obj6_need),
        "weight": 8,
    })

    # Objective 7: Alliance Wars Surrendered (optional)
    obj7_need = 1
    obj7_have = alliance_wars_surrendered_total
    objectives.append({
        "id": "obj_alliance_wars_surrendered",
        "title": "Alliance Wars Surrendered",
        "desc": f"Surrender {obj7_need} alliance war",
        "have": int(obj7_have),
        "need": int(obj7_need),
        "done": bool(obj7_have >= obj7_need),
        "weight": 3,
    })

    # Objective 8: Keys Minted (always present, by_tier deterministically sorted)
    keys_minted_by_tier = stats.get("keys_minted_by_tier") if isinstance(stats.get("keys_minted_by_tier"), dict) else {}
    if not isinstance(keys_minted_by_tier, dict):
        keys_minted_by_tier = {}
    # Ensure by_tier always present and sorted
    by_tier_minted: Dict[str, int] = {}
    for tier_key in sorted(keys_minted_by_tier.keys()):
        by_tier_minted[str(tier_key)] = int(keys_minted_by_tier.get(tier_key) or 0)
    obj8_need = 10
    obj8_have = keys_minted_total
    objectives.append({
        "id": "obj_keys_minted",
        "title": "Keys Minted",
        "desc": f"Mint {obj8_need} keys",
        "have": int(obj8_have),
        "need": int(obj8_need),
        "done": bool(obj8_have >= obj8_need),
        "weight": 4,
        "by_tier": by_tier_minted,
    })

    # Objective 9: Keys Spent (always present, by_tier deterministically sorted)
    keys_spent_by_tier = stats.get("keys_spent_by_tier") if isinstance(stats.get("keys_spent_by_tier"), dict) else {}
    if not isinstance(keys_spent_by_tier, dict):
        keys_spent_by_tier = {}
    # Ensure by_tier always present and sorted
    by_tier_spent: Dict[str, int] = {}
    for tier_key in sorted(keys_spent_by_tier.keys()):
        by_tier_spent[str(tier_key)] = int(keys_spent_by_tier.get(tier_key) or 0)
    obj9_need = 5
    obj9_have = keys_spent_total
    objectives.append({
        "id": "obj_keys_spent",
        "title": "Keys Spent",
        "desc": f"Spend {obj9_need} keys",
        "have": int(obj9_have),
        "need": int(obj9_need),
        "done": bool(obj9_have >= obj9_need),
        "weight": 4,
        "by_tier": by_tier_spent,
    })

    # Objective 10: Keys Traded (always present, by_tier deterministically sorted)
    keys_traded_total = int(stats.get("keys_traded_total") or 0)
    keys_traded_by_tier = stats.get("keys_traded_by_tier") if isinstance(stats.get("keys_traded_by_tier"), dict) else {}
    if not isinstance(keys_traded_by_tier, dict):
        keys_traded_by_tier = {}
    # Ensure by_tier always present and sorted
    by_tier_traded: Dict[str, int] = {}
    for tier_key in sorted(keys_traded_by_tier.keys()):
        by_tier_traded[str(tier_key)] = int(keys_traded_by_tier.get(tier_key) or 0)
    obj10_need = 3
    obj10_have = keys_traded_total
    objectives.append({
        "id": "obj_keys_traded",
        "title": "Keys Traded",
        "desc": f"Trade {obj10_need} keys",
        "have": int(obj10_have),
        "need": int(obj10_need),
        "done": bool(obj10_have >= obj10_need),
        "weight": 3,
        "by_tier": by_tier_traded,
    })

    # Objective 11: Villages Total
    obj11_need = 20
    obj11_have = villages_total
    objectives.append({
        "id": "obj_villages_total",
        "title": "Villages Total",
        "desc": f"Have {obj11_need} non-NPC villages",
        "have": int(obj11_have),
        "need": int(obj11_need),
        "done": bool(obj11_have >= obj11_need),
        "weight": 5,
    })

    # Objective 12: DD Expeditions Completed
    # Count expeditions with status RESOLVED from expeditions.json
    expeditions_doc = _read_json(wd / "expeditions.json", {"schema": "expeditions_v1", "items": []})
    expeditions_items = expeditions_doc.get("items") if isinstance(expeditions_doc, dict) else []
    if not isinstance(expeditions_items, list):
        expeditions_items = []
    dd_expeditions_completed = 0
    for exp_item in expeditions_items:
        if isinstance(exp_item, dict) and str(exp_item.get("status") or "") == "RESOLVED":
            # Check if it's a DD expedition (has node_id field)
            if "node_id" in exp_item:
                dd_expeditions_completed += 1
    obj12_need = 10
    obj12_have = dd_expeditions_completed
    objectives.append({
        "id": "obj_dd_expeditions_completed",
        "title": "DD Expeditions Completed",
        "desc": f"Complete {obj12_need} DD expeditions",
        "have": int(obj12_have),
        "need": int(obj12_need),
        "done": bool(obj12_have >= obj12_need),
        "weight": 6,
    })

    # Objective 13: Injuries Total (already exists in stats reset list)
    injuries_total = int(stats.get("injuries_total") or 0)
    obj13_need = 5
    obj13_have = injuries_total
    objectives.append({
        "id": "obj_injuries_total",
        "title": "Injuries Total",
        "desc": f"Suffer {obj13_need} total injuries",
        "have": int(obj13_have),
        "need": int(obj13_need),
        "done": bool(obj13_have >= obj13_need),
        "weight": 2,
    })

    # Compute score: sum of (done * weight) + partial progress
    score = 0
    breakdown: Dict[str, Any] = {}
    for obj in objectives:
        obj_id = str(obj.get("id") or "")
        weight = int(obj.get("weight") or 0)
        done = bool(obj.get("done"))
        have = int(obj.get("have") or 0)
        need = int(obj.get("need") or 0)
        if done:
            score += weight
        elif need > 0:
            # Partial progress: (have / need) * weight
            partial = int((have * weight) // need)
            score += partial
        breakdown[obj_id] = {
            "done": done,
            "weight": weight,
            "contribution": weight if done else (int((have * weight) // need) if need > 0 else 0),
        }

    return {
        "schema": "season_objectives_v1",
        "tick": int(tick),
        "season_id": season_id if season_id else None,
        "objectives": objectives,
        "score": int(score),
        "breakdown": breakdown,
    }
