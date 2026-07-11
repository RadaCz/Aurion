"""Social surface v1 — read-only rank, rivals, alliance tease for play.html."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def _player_scores(workdir: str) -> List[Dict[str, Any]]:
    wd = Path(workdir)
    stats = _read_json(wd / "player_stats.json", {"players": {}})
    pm = stats.get("players") if isinstance(stats.get("players"), dict) else {}
    vdoc = _read_json(wd / "villages.json", {"villages": {}})
    vmap = vdoc.get("villages") if isinstance(vdoc.get("villages"), dict) else {}
    buildings_sum: Dict[str, int] = {}
    if isinstance(vmap, dict):
        for vv in vmap.values():
            if not isinstance(vv, dict):
                continue
            pid = str(vv.get("owner_id") or "")
            if not pid or pid.startswith("npc_"):
                continue
            b = vv.get("buildings") if isinstance(vv.get("buildings"), dict) else {}
            buildings_sum[pid] = buildings_sum.get(pid, 0) + sum(int(lv or 0) for lv in b.values())

    items: List[Dict[str, Any]] = []
    if isinstance(pm, dict):
        for pid, rec in pm.items():
            if not isinstance(rec, dict) or str(pid).startswith("npc_"):
                continue
            loot = int(rec.get("total_loot") or 0)
            wins = int(rec.get("wins") or 0)
            build = int(buildings_sum.get(str(pid)) or 0)
            score = loot + wins + build
            items.append({
                "player_id": str(pid),
                "score_total": score,
                "wins_npc_tier1": int(rec.get("npc_tier1_wins") or 0),
            })
    for pid, build in buildings_sum.items():
        if any(it["player_id"] == pid for it in items):
            continue
        items.append({"player_id": pid, "score_total": build, "wins_npc_tier1": 0})

    items.sort(key=lambda r: (-int(r.get("score_total") or 0), str(r.get("player_id") or "")))
    return items


def _dist(x1: int, y1: int, x2: int, y2: int) -> float:
    return math.hypot(float(x1 - x2), float(y1 - y2))


def _nearest_rival(
    workdir: str,
    *,
    player_id: str,
    my_village_id: Optional[str],
) -> Optional[Dict[str, Any]]:
    if not my_village_id:
        return None
    wd = Path(workdir)
    vdoc = _read_json(wd / "villages.json", {"villages": {}})
    vmap = vdoc.get("villages") if isinstance(vdoc.get("villages"), dict) else {}
    me = vmap.get(my_village_id) if isinstance(vmap, dict) else None
    if not isinstance(me, dict):
        return None
    try:
        mx, my = int(me.get("x") or 0), int(me.get("y") or 0)
    except (TypeError, ValueError):
        return None

    best: Optional[Tuple[float, Dict[str, Any]]] = None
    for vid, vv in sorted(vmap.items()):
        if not isinstance(vv, dict):
            continue
        owner = str(vv.get("owner_id") or "")
        if not owner or owner == player_id or owner.startswith("npc_"):
            continue
        try:
            vx = int(vv.get("x") or 0)
            vy = int(vv.get("y") or 0)
        except (TypeError, ValueError) as e:
            _ = e
            vx, vy = 0, 0
        d = _dist(mx, my, vx, vy)
        troops = vv.get("troops") if isinstance(vv.get("troops"), dict) else {}
        power = sum(int(troops.get(k) or 0) for k in troops) * 10
        res = vv.get("resources") if isinstance(vv.get("resources"), dict) else {}
        power += sum(int(res.get(k) or 0) for k in ("wood", "clay", "iron", "food"))
        entry = {"player_id": owner, "village_id": vid, "distance": round(d, 1), "power": power}
        if best is None or d < best[0]:
            best = (d, entry)
    return best[1] if best else None


def build_social_surface(
    workdir: str,
    *,
    player_id: str,
    village_id: Optional[str] = None,
    alliance: Optional[Dict[str, Any]] = None,
    my_score: Optional[int] = None,
) -> Dict[str, Any]:
    """Rank + rival + alliance tease (read-only)."""
    pid = str(player_id or "").strip()
    items = _player_scores(workdir)
    rank = 0
    my_item: Optional[Dict[str, Any]] = None
    for i, it in enumerate(items, start=1):
        if it.get("player_id") == pid:
            rank = i
            my_item = it
            break
    if my_item is None and pid:
        sc = int(my_score or 0)
        my_item = {"player_id": pid, "score_total": sc, "wins_npc_tier1": 0}
        items.append(my_item)
        items.sort(key=lambda r: (-int(r.get("score_total") or 0), str(r.get("player_id") or "")))
        for i, it in enumerate(items, start=1):
            if it.get("player_id") == pid:
                rank = i
                break

    top = items[:5]
    leader = items[0] if items else None
    gap_to_leader = 0
    if leader and my_item and leader.get("player_id") != pid:
        gap_to_leader = max(0, int(leader.get("score_total") or 0) - int(my_item.get("score_total") or 0))

    rival = _nearest_rival(workdir, player_id=pid, my_village_id=village_id)
    rival_gap = 0
    if rival and my_item:
        rival_gap = max(0, int(rival.get("power") or 0) - int(my_item.get("score_total") or 0))

    al = alliance if isinstance(alliance, dict) else {}
    in_alliance = bool(al.get("tag"))

    headline = ""
    headline_key = ""
    headline_params: Dict[str, Any] = {}
    if rank == 1:
        if len(items) <= 1:
            headline = "Rank #1"
            headline_key = "social.headline.onlyPlayer"
        else:
            headline = "Leading the season"
            headline_key = "social.headline.leading"
    elif rank > 0:
        headline = f"Rank #{rank} · {gap_to_leader} points behind the leader"
        headline_key = "social.headline.rank"
        headline_params = {"rank": rank, "gap": gap_to_leader}
    if rival and rival_gap > 0:
        headline = f"Neighbor {rival.get('player_id', '?')} is stronger (+{rival_gap})"
        headline_key = "social.headline.rivalStronger"
        headline_params = {"player": rival.get("player_id", "?"), "gap": rival_gap}

    return {
        "schema": "social_surface_v1",
        "rank": rank,
        "players_total": len(items),
        "my_score": int((my_item or {}).get("score_total") or 0),
        "gap_to_leader": gap_to_leader,
        "top_players": top,
        "rival_nearby": rival,
        "rival_gap": rival_gap,
        "in_alliance": in_alliance,
        "alliance_tag": al.get("tag"),
        "alliance_tease": (
            None if in_alliance else {
                "headline": "Join an alliance",
                "headline_key": "social.allianceTease.headline",
                "detail": "Unlock joint wars and treasury after your second raid win.",
                "detail_key": "social.allianceTease.detail",
                "show_after_raid_wins": 2,
            }
        ),
        "headline": headline,
        "headline_key": headline_key,
        "headline_params": headline_params,
    }
