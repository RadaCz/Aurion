"""Region Effects v1 - Connecting dominance to economy (Game 1.1).

Region control grants:
- Production multipliers
- Market fee reduction
- PvE spawn rarity boost
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps


def _read_json(path: Path, default: Any = None) -> Any:
    """Read JSON file with default."""
    if not path.exists():
        return default if default is not None else {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return default if default is not None else {}


def compute_region_effects(
    *,
    workdir: str,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Compute region effects based on dominance.
    
    Args:
        workdir: Game workdir
        repo_root: Repository root (default: resolve from this file)
    
    Returns:
        dict with region_effects, production_multipliers, market_fee_reductions, pve_spawn_rarity
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    
    work_path = Path(workdir).resolve()
    
    # Load dominance snapshot
    dominance_path = work_path / "ops" / "dominance_snapshot.json"
    dominance = _read_json(dominance_path, {})
    
    # Load world state
    world_path = work_path / "world.json"
    world = _read_json(world_path, {})
    tick = int(world.get("tick", 0) or 0)
    
    # Compute region effects
    region_effects = {}
    production_multipliers = {}
    market_fee_reductions = {}
    pve_spawn_rarity = {}
    
    # Extract top players by region (simplified: use dominance winners)
    if isinstance(dominance, dict):
        winners = dominance.get("winners", [])
        if isinstance(winners, list) and len(winners) > 0:
            # Top player controls primary region
            top_player = winners[0]
            if isinstance(top_player, dict):
                player_id = str(top_player.get("player_id", ""))
                score = int(top_player.get("score", 0) or 0)
                
                # Dominance threshold → economy governor
                if score >= 5000:
                    region_id = "primary"
                    region_effects[region_id] = {
                        "controller": player_id,
                        "dominance_score": score,
                        "economy_governor": True,
                    }
                    
                    # Production multipliers (controlled region)
                    production_multipliers[region_id] = {
                        "wood": 1.2,
                        "clay": 1.2,
                        "iron": 1.2,
                        "food": 1.2,
                    }
                    
                    # Market fee reduction
                    market_fee_reductions[region_id] = 0.8  # 20% reduction
                    
                    # PvE spawn rarity boost
                    pve_spawn_rarity[region_id] = {
                        "t1": 1.0,
                        "t2": 1.3,
                        "t3": 1.5,
                    }
    
    return {
        "schema": "region_effects_v1",
        "tick": tick,
        "region_effects": region_effects,
        "production_multipliers": production_multipliers,
        "market_fee_reductions": market_fee_reductions,
        "pve_spawn_rarity": pve_spawn_rarity,
    }


def export_region_effects_snapshot(
    *,
    repo_root: str | Path | None = None,
    workdir: str,
) -> Dict[str, Any]:
    """Export region effects snapshot to game/out/region_effects_snapshot.json.
    
    Returns:
        dict with export_path, export_hash
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    else:
        repo_root = Path(repo_root).resolve()
    
    effects_data = compute_region_effects(workdir=workdir, repo_root=repo_root)
    
    # Write to game/out/region_effects_snapshot.json
    out_dir = repo_root / "game" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    export_path = out_dir / "region_effects_snapshot.json"
    
    export_json = canonical_dumps(effects_data)
    export_path.write_text(export_json + "\n", encoding="utf-8")
    
    # Calculate hash
    import hashlib
    export_hash = hashlib.sha256(export_json.encode("utf-8")).hexdigest()
    
    return {
        "export_path": str(export_path),
        "export_hash": export_hash,
    }
