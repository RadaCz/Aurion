"""KROK 48: Quest rewards SSOT - server-side reward claim logic.

This module provides the single source of truth for quest rewards.
Rewards are applied as events + ledger entries for audit/proof.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _write_json_atomic(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    try:
        tmp.write_text(canonical_dumps(obj), encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(p)


def load_quest_rewards_state(workdir: str) -> Dict[str, Any]:
    """Load quest rewards claim state (idempotence tracking)."""
    wd = Path(workdir)
    return _read_json(wd / "quest_rewards.json", {"schema": "quest_rewards_v1", "claims": {}})


def save_quest_rewards_state(workdir: str, state: Dict[str, Any]) -> None:
    """Save quest rewards claim state."""
    wd = Path(workdir)
    _write_json_atomic(wd / "quest_rewards.json", state)


def get_quest_reward(quest_id: str, quest_def: Dict[str, Any]) -> Dict[str, Any]:
    """Get reward definition for a quest (SSOT).
    
    Args:
        quest_id: Quest ID
        quest_def: Quest definition from quests JSON
        
    Returns:
        Reward dict with resource amounts
    """
    reward = quest_def.get("reward", {})
    if not isinstance(reward, dict):
        return {}
    return {
        "wood": int(reward.get("wood", 0) or 0),
        "clay": int(reward.get("clay", 0) or 0),
        "iron": int(reward.get("iron", 0) or 0),
        "food": int(reward.get("food", 0) or 0),
    }


def claim_quest_reward(
    workdir: str,
    player_id: str,
    quest_id: str,
    client_request_id: str,
    quest_def: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Claim a quest reward (idempotent).
    
    Args:
        workdir: Game workdir
        player_id: Player ID
        quest_id: Quest ID
        client_request_id: Client request ID for idempotence
        quest_def: Optional quest definition (if not provided, will be loaded)
        
    Returns:
        Result dict with:
            - ok: bool
            - reward: dict with resource amounts (if claimed)
            - already_claimed: bool (if already claimed)
            - error: str (if error)
    """
    wd = Path(workdir)
    
    # Load quest definition if not provided
    if quest_def is None:
        try:
            # Find repo root (same logic as service.py: Path(__file__).resolve().parents[2])
            current_file = Path(__file__).resolve()
            # game/mvp/quest_rewards.py -> repo root is 2 levels up
            repo_root = current_file.parents[2]
            qpath = repo_root / "game" / "content" / "quests" / "open_beta_quests_v1.json"
            
            # If not found, try to find it by searching from workdir
            if not qpath.exists():
                wd_path = Path(workdir)
                # Try to find repo root from workdir (workdir might be inside repo)
                for parent in wd_path.parents:
                    candidate = parent / "game" / "content" / "quests" / "open_beta_quests_v1.json"
                    if candidate.exists():
                        qpath = candidate
                        break
            
            if not qpath.exists():
                return {"ok": False, "error": "quest_file_not_found", "tried_path": str(qpath)}
            
            qdoc = json.loads(qpath.read_text(encoding="utf-8"))
            qlines = qdoc.get("questlines", {})
            quest_def = None
            for qline in qlines.values():
                if isinstance(qline, dict):
                    quests = qline.get("quests", [])
                    for q in quests:
                        if isinstance(q, dict) and q.get("id") == quest_id:
                            quest_def = q
                            break
                if quest_def:
                    break
            if not quest_def:
                return {"ok": False, "error": "quest_not_found", "quest_id": quest_id}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            return {"ok": False, "error": "quest_load_failed", "detail": str(e)}
    
    # Get reward
    reward = get_quest_reward(quest_id, quest_def)
    if not reward or sum(reward.values()) == 0:
        return {"ok": False, "error": "no_reward"}
    
    # Load claim state
    state = load_quest_rewards_state(workdir)
    claims = state.get("claims", {})
    if not isinstance(claims, dict):
        claims = {}
        state["claims"] = claims
    
    # Check idempotence: same quest_id + client_request_id
    claim_key = f"{player_id}:{quest_id}:{client_request_id}"
    if claim_key in claims:
        # Already claimed - return same result
        existing = claims[claim_key]
        return {
            "ok": True,
            "reward": existing.get("reward", {}),
            "already_claimed": True,
            "claimed_at_tick": existing.get("claimed_at_tick", 0),
        }
    
    # Load world state to get current tick
    world = _read_json(wd / "world.json", {"tick": 0})
    current_tick = int(world.get("tick", 0) or 0)
    
    # Load villages to apply reward
    villages_doc = _read_json(wd / "villages.json", {"villages": {}})
    villages = villages_doc.get("villages", {})
    
    # Find player village
    player_vid = None
    for vid, v in villages.items():
        if isinstance(v, dict) and v.get("owner_id") == player_id:
            player_vid = vid
            break
    
    if not player_vid:
        return {"ok": False, "error": "village_not_found"}
    
    player_v = villages.get(player_vid, {})
    if not isinstance(player_v, dict):
        return {"ok": False, "error": "village_invalid"}
    
    # Apply reward to village resources
    resources = player_v.get("resources", {})
    if not isinstance(resources, dict):
        resources = {}
        player_v["resources"] = resources
    
    for resource_type in ("wood", "clay", "iron", "food"):
        current = int(resources.get(resource_type, 0) or 0)
        reward_amount = int(reward.get(resource_type, 0) or 0)
        resources[resource_type] = current + reward_amount
    
    # Save villages
    villages[player_vid] = player_v
    villages_doc["villages"] = villages
    _write_json_atomic(wd / "villages.json", villages_doc)
    
    # Record claim (idempotence)
    claims[claim_key] = {
        "player_id": player_id,
        "quest_id": quest_id,
        "client_request_id": client_request_id,
        "reward": reward,
        "claimed_at_tick": current_tick,
    }
    state["claims"] = claims
    save_quest_rewards_state(workdir, state)
    
    # Append event for audit
    try:
        from game.mvp.activity import append_event
        append_event(
            workdir,
            event_type="QUEST_REWARD_CLAIMED",
            tick=current_tick,
            player_id=player_id,
            payload={
                "quest_id": quest_id,
                "client_request_id": client_request_id,
                "reward": reward,
            },
        )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("QUEST_REWARDS_EVENT_APPEND_FAILED") from e
    
    return {
        "ok": True,
        "reward": reward,
        "already_claimed": False,
        "claimed_at_tick": current_tick,
    }
