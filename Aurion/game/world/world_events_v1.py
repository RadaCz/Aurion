"""World Events v1 - Deterministic events connecting PvE ↔ PvP (Game 1.1).

World events are triggered by:
- Tick thresholds
- Dominance thresholds
- PvE chain completion
- PvP raid outcomes

Events modify:
- Dungeon loot tables
- PvP bonuses in regions
- Alliance objectives

All events are deterministic (function of world state).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps


def _read_json(path: Path, default: Any = None) -> Any:
    """Read JSON file with default."""
    if not path.exists():
        return default if default is not None else {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return default if default is not None else {}


def _get_tick(workdir: str) -> int:
    """Get current tick from world.json."""
    world_path = Path(workdir) / "world.json"
    if not world_path.exists():
        return 0
    try:
        world = json.loads(world_path.read_text(encoding="utf-8"))
        return int(world.get("tick", 0) or 0)
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, KeyError):
        return 0


def compute_world_events(
    *,
    workdir: str,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Compute active world events based on world state.
    
    Args:
        workdir: Game workdir
        repo_root: Repository root (default: resolve from this file)
    
    Returns:
        dict with active_events, dungeon_modifiers, pvp_bonuses, alliance_objectives
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    
    work_path = Path(workdir).resolve()
    
    # Load world state
    world_path = work_path / "world.json"
    world = _read_json(world_path, {})
    tick = int(world.get("tick", 0) or 0)
    
    # Load dominance snapshot
    dominance_path = work_path / "ops" / "dominance_snapshot.json"
    dominance = _read_json(dominance_path, {})
    
    # Load PvE completion state
    pve_last_run_path = repo_root / "game" / "out" / "pve_last_run.json"
    pve_last_run = _read_json(pve_last_run_path, {})
    
    # Load PvP raid state
    pvp_last_raid_path = repo_root / "game" / "out" / "pvp_last_raid.json"
    pvp_last_raid = _read_json(pvp_last_raid_path, {})
    
    active_events = []
    dungeon_modifiers = {}
    pvp_bonuses = {}
    alliance_objectives = {}
    
    # Event 1: Tick threshold events
    if tick >= 1000:
        active_events.append({
            "event_id": "tick_threshold_1000",
            "type": "tick_threshold",
            "tick": tick,
            "effects": {
                "dungeon_loot_multiplier": 1.2,
                "pvp_bonus_region_control": 1.1,
            },
        })
        dungeon_modifiers["loot_multiplier"] = 1.2
        pvp_bonuses["region_control_bonus"] = 1.1
    
    # Event 2: Dominance threshold events
    top_player = None
    if isinstance(dominance, dict):
        winners = dominance.get("winners", [])
        if winners and isinstance(winners, list) and len(winners) > 0:
            top_player = winners[0]
            if isinstance(top_player, dict):
                score = int(top_player.get("score", 0) or 0)
                if score >= 10000:
                    active_events.append({
                        "event_id": "dominance_threshold_10000",
                        "type": "dominance_threshold",
                        "player_id": str(top_player.get("player_id", "")),
                        "score": score,
                        "effects": {
                            "dungeon_tier_unlock": "t3",
                            "pvp_raid_bonus": 1.15,
                        },
                    })
                    dungeon_modifiers["tier_unlock"] = "t3"
                    pvp_bonuses["raid_bonus"] = 1.15
    
    # Event 3: PvE chain completion
    if isinstance(pve_last_run, dict):
        status = str(pve_last_run.get("status", ""))
        tier = str(pve_last_run.get("tier", ""))
        if status == "RESOLVED" and tier == "t3":
            active_events.append({
                "event_id": "pve_t3_chain_complete",
                "type": "pve_chain",
                "tier": tier,
                "effects": {
                    "dungeon_key_drop_rate": 1.5,
                    "pvp_intel_bonus": 1.2,
                },
            })
            dungeon_modifiers["key_drop_rate"] = 1.5
            pvp_bonuses["intel_bonus"] = 1.2
    
    # Event 4: PvP raid outcome events
    if isinstance(pvp_last_raid, dict):
        result = str(pvp_last_raid.get("result", ""))
        if result == "SUCCESS":
            active_events.append({
                "event_id": "pvp_raid_success_chain",
                "type": "pvp_outcome",
                "result": result,
                "effects": {
                    "region_pressure_increase": 1.3,
                    "alliance_objective_boost": 1.1,
                },
            })
            alliance_objectives["raid_success_boost"] = 1.1
    
    return {
        "schema": "world_events_v1",
        "tick": tick,
        "active_events": active_events,
        "dungeon_modifiers": dungeon_modifiers,
        "pvp_bonuses": pvp_bonuses,
        "alliance_objectives": alliance_objectives,
    }


def export_world_events_snapshot(
    *,
    repo_root: str | Path | None = None,
    workdir: str,
) -> Dict[str, Any]:
    """Export world events snapshot to game/out/world_events_snapshot.json.
    
    Returns:
        dict with export_path, export_hash
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    else:
        repo_root = Path(repo_root).resolve()
    
    events_data = compute_world_events(workdir=workdir, repo_root=repo_root)
    
    # Write to game/out/world_events_snapshot.json
    out_dir = repo_root / "game" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    export_path = out_dir / "world_events_snapshot.json"
    
    export_json = canonical_dumps(events_data)
    export_path.write_text(export_json + "\n", encoding="utf-8")
    
    # Calculate hash
    import hashlib
    export_hash = hashlib.sha256(export_json.encode("utf-8")).hexdigest()
    
    return {
        "export_path": str(export_path),
        "export_hash": export_hash,
    }
