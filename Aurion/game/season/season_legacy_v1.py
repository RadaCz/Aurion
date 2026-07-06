"""Season Legacy v1 - Permanent memory across seasons (Game 1.1).

Season legacy includes:
- Permanent unlocks (next season)
- Relics (persistent bonuses)
- World history entries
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


def compute_season_legacy(
    *,
    workdir: str,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Compute season legacy from season results.
    
    Args:
        workdir: Game workdir
        repo_root: Repository root (default: resolve from this file)
    
    Returns:
        dict with permanent_unlocks, relics, world_history
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    
    work_path = Path(workdir).resolve()
    
    # Load season dominance results
    dominance_path = work_path / "ops" / "dominance_snapshot.json"
    dominance = _read_json(dominance_path, {})
    
    # Load world state
    world_path = work_path / "world.json"
    world = _read_json(world_path, {})
    season_id = str(world.get("season_id", ""))
    tick = int(world.get("tick", 0) or 0)
    
    permanent_unlocks = {}
    relics = {}
    world_history = []
    
    # Extract winners for permanent unlocks
    if isinstance(dominance, dict):
        winners = dominance.get("winners", [])
        if isinstance(winners, list) and len(winners) > 0:
            # Top 3 players get permanent unlocks
            for i, winner in enumerate(winners[:3]):
                if isinstance(winner, dict):
                    player_id = str(winner.get("player_id", ""))
                    score = int(winner.get("score", 0) or 0)
                    rank = i + 1
                    
                    # Permanent unlocks based on rank
                    if rank == 1:
                        permanent_unlocks[player_id] = {
                            "unlock_type": "season_champion",
                            "unlock_id": f"season_{season_id}_champion",
                            "benefits": {
                                "starting_resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100},
                                "research_points": 50,
                            },
                        }
                        # Relic for champion
                        relics[f"relic_{season_id}_champion"] = {
                            "relic_id": f"relic_{season_id}_champion",
                            "owner_id": player_id,
                            "bonus_type": "production_multiplier",
                            "bonus_value": 1.1,  # 10% production boost
                        }
                    elif rank == 2:
                        permanent_unlocks[player_id] = {
                            "unlock_type": "season_runner_up",
                            "unlock_id": f"season_{season_id}_runner_up",
                            "benefits": {
                                "starting_resources": {"wood": 50, "clay": 50, "iron": 50, "food": 50},
                                "research_points": 25,
                            },
                        }
                    elif rank == 3:
                        permanent_unlocks[player_id] = {
                            "unlock_type": "season_third",
                            "unlock_id": f"season_{season_id}_third",
                            "benefits": {
                                "starting_resources": {"wood": 25, "clay": 25, "iron": 25, "food": 25},
                                "research_points": 10,
                            },
                        }
                    
                    # World history entry
                    world_history.append({
                        "season_id": season_id,
                        "tick": tick,
                        "event_type": "season_ranking",
                        "player_id": player_id,
                        "rank": rank,
                        "score": score,
                    })
    
    # Alliance achievements
    alliances_path = work_path / "alliances.json"
    alliances = _read_json(alliances_path, {})
    if isinstance(alliances, dict):
        alliance_map = alliances.get("alliances", {})
        if isinstance(alliance_map, dict):
            # Top alliance gets relic
            top_alliance = None
            max_treasury = 0
            for alliance_id, alliance_data in alliance_map.items():
                if isinstance(alliance_data, dict):
                    treasury = int(alliance_data.get("treasury", {}).get("total", 0) or 0)
                    if treasury > max_treasury:
                        max_treasury = treasury
                        top_alliance = alliance_id
            
            if top_alliance:
                relics[f"relic_{season_id}_alliance"] = {
                    "relic_id": f"relic_{season_id}_alliance",
                    "alliance_id": str(top_alliance),
                    "bonus_type": "alliance_treasury_bonus",
                    "bonus_value": 1.05,  # 5% treasury bonus
                }
                
                world_history.append({
                    "season_id": season_id,
                    "tick": tick,
                    "event_type": "alliance_achievement",
                    "alliance_id": str(top_alliance),
                    "achievement": "richest_alliance",
                })
    
    return {
        "schema": "season_legacy_v1",
        "season_id": season_id,
        "tick": tick,
        "permanent_unlocks": permanent_unlocks,
        "relics": relics,
        "world_history": world_history,
    }


def export_season_legacy(
    *,
    repo_root: str | Path | None = None,
    workdir: str,
) -> Dict[str, Any]:
    """Export season legacy to game/out/season_legacy.json.
    
    Returns:
        dict with export_path, export_hash
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    else:
        repo_root = Path(repo_root).resolve()
    
    legacy_data = compute_season_legacy(workdir=workdir, repo_root=repo_root)
    
    # Write to game/out/season_legacy.json
    out_dir = repo_root / "game" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    export_path = out_dir / "season_legacy.json"
    
    export_json = canonical_dumps(legacy_data)
    export_path.write_text(export_json + "\n", encoding="utf-8")
    
    # Calculate hash
    import hashlib
    export_hash = hashlib.sha256(export_json.encode("utf-8")).hexdigest()
    
    return {
        "export_path": str(export_path),
        "export_hash": export_hash,
    }
