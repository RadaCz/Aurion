"""KROK 51: Alliance objectives (weekly) + reward split.

Alliance objectives track progress from events (trades completed, battles won, tiles controlled).
Reward split is deterministic based on participation event count.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from game.mvp.alliances import load_alliances, save_alliances, AllianceError


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _get_tick(workdir: str) -> int:
    w = _read_json(Path(workdir) / "world.json", {"tick": 0})
    try:
        return int(w.get("tick") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return 0


def update_alliance_objective_progress(
    workdir: str,
    player_id: str,
    event_type: str,
    amount: int = 1,
) -> Dict[str, Any]:
    """Update alliance objective progress from an event.
    
    Args:
        workdir: Game workdir
        player_id: Player ID who triggered the event
        event_type: Event type (e.g., "BATTLE_WON", "TRADE_COMPLETED", "TILE_CONTROLLED")
        amount: Progress amount (default 1)
        
    Returns:
        Result dict with ok status
    """
    doc = load_alliances(workdir)
    member_of = doc.get("member_of", {})
    if not isinstance(member_of, dict):
        return {"ok": False, "error": "bad_state"}
    
    tag = member_of.get(str(player_id))
    if not tag:
        return {"ok": False, "error": "not_in_alliance"}
    
    alliances = doc.get("alliances", {})
    if not isinstance(alliances, dict):
        return {"ok": False, "error": "bad_state"}
    
    alliance = alliances.get(tag)
    if not isinstance(alliance, dict):
        return {"ok": False, "error": "alliance_not_found"}
    
    # KROK 51: Initialize objective_v1 if not present
    obj_v1 = alliance.get("objective_v1", {})
    if not isinstance(obj_v1, dict):
        obj_v1 = {
            "current_objective": None,
            "progress": {},
            "reward_split": {},
            "last_reset_tick": _get_tick(workdir),
        }
        alliance["objective_v1"] = obj_v1
    
    # Update progress
    progress = obj_v1.get("progress", {})
    if not isinstance(progress, dict):
        progress = {}
        obj_v1["progress"] = progress
    
    current = int(progress.get(event_type, 0) or 0)
    progress[event_type] = current + int(amount)
    
    # Update reward split (participation count)
    reward_split = obj_v1.get("reward_split", {})
    if not isinstance(reward_split, dict):
        reward_split = {}
        obj_v1["reward_split"] = reward_split
    
    player_count = int(reward_split.get(str(player_id), 0) or 0)
    reward_split[str(player_id)] = player_count + int(amount)
    
    alliance["objective_v1"] = obj_v1
    alliances[tag] = alliance
    doc["alliances"] = alliances
    save_alliances(workdir, doc)
    
    return {"ok": True, "tag": tag, "progress": progress, "reward_split": reward_split}


def get_alliance_objective_progress(workdir: str, tag: str) -> Dict[str, Any]:
    """Get current alliance objective progress.
    
    Args:
        workdir: Game workdir
        tag: Alliance tag
        
    Returns:
        Objective progress dict
    """
    doc = load_alliances(workdir)
    alliances = doc.get("alliances", {})
    if not isinstance(alliances, dict):
        return {"ok": False, "error": "bad_state"}
    
    alliance = alliances.get(tag)
    if not isinstance(alliance, dict):
        return {"ok": False, "error": "alliance_not_found"}
    
    obj_v1 = alliance.get("objective_v1", {})
    if not isinstance(obj_v1, dict):
        return {
            "ok": True,
            "current_objective": None,
            "progress": {},
            "reward_split": {},
        }
    
    return {
        "ok": True,
        "current_objective": obj_v1.get("current_objective"),
        "progress": obj_v1.get("progress", {}),
        "reward_split": obj_v1.get("reward_split", {}),
    }


def split_alliance_reward(
    workdir: str,
    tag: str,
    total_reward: Dict[str, int],
) -> Dict[str, Dict[str, int]]:
    """Split alliance reward deterministically based on participation.
    
    Args:
        workdir: Game workdir
        tag: Alliance tag
        total_reward: Total reward dict (wood, clay, iron, food)
        
    Returns:
        Dict mapping player_id -> reward dict
    """
    doc = load_alliances(workdir)
    alliances = doc.get("alliances", {})
    if not isinstance(alliances, dict):
        return {}
    
    alliance = alliances.get(tag)
    if not isinstance(alliance, dict):
        return {}
    
    obj_v1 = alliance.get("objective_v1", {})
    if not isinstance(obj_v1, dict):
        return {}
    
    reward_split = obj_v1.get("reward_split", {})
    if not isinstance(reward_split, dict) or not reward_split:
        # Equal split if no participation data
        members = alliance.get("members", [])
        if not isinstance(members, list) or not members:
            return {}
        
        per_player = {}
        for resource_type, total in total_reward.items():
            per_player[resource_type] = total // len(members)
        
        result = {}
        for member_id in members:
            result[str(member_id)] = dict(per_player)
        return result
    
    # Split based on participation count (deterministic integer math)
    # No floats: allocate floor shares then distribute remainder by sorted player_id.
    total_participation = 0
    for _pid, v in reward_split.items():
        try:
            total_participation += int(v)
        except (OSError, ValueError, TypeError, KeyError) as e:
            raise AssertionError("ALLIANCE_OBJECTIVES_PARTICIPATION_PARSE_FAILED") from e
    if total_participation <= 0:
        return {}

    # Deterministic iteration order
    pids = sorted([str(k) for k in reward_split.keys() if str(k)])
    weights = {}
    for pid in pids:
        try:
            weights[pid] = max(0, int(reward_split.get(pid, 0) or 0))
        except (OSError, ValueError, TypeError, KeyError):
            weights[pid] = 0
    # Initialize result with zeros
    result: Dict[str, Dict[str, int]] = {pid: {} for pid in pids}
    for pid in pids:
        for r in sorted([str(k) for k in total_reward.keys()]):
            result[pid][r] = 0

    for r in sorted([str(k) for k in total_reward.keys()]):
        try:
            total = int(total_reward.get(r, 0) or 0)
        except (OSError, ValueError, TypeError, KeyError):
            total = 0
        if total <= 0:
            continue
        allocated = 0
        for pid in pids:
            w = int(weights.get(pid, 0) or 0)
            share = (total * w) // total_participation
            result[pid][r] = int(share)
            allocated += int(share)
        remainder = int(total - allocated)
        if remainder > 0:
            # Distribute remaining units deterministically (player_id order)
            idx = 0
            while remainder > 0 and pids:
                pid = pids[idx % len(pids)]
                result[pid][r] = int(result[pid][r]) + 1
                remainder -= 1
                idx += 1

    return result
