"""Alliance Governance v1 - Political entity with internal dynamics (Game 1.1).

Alliance features:
- Internal conflicts (resource allocation)
- Alliance-wide decisions (sacrifice mechanics)
- Treasury investment (research / war / economy)
- Alliance-wide debuffs (bad decisions)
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


def compute_alliance_governance(
    *,
    workdir: str,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Compute alliance governance state.
    
    Args:
        workdir: Game workdir
        repo_root: Repository root (default: resolve from this file)
    
    Returns:
        dict with conflicts, decisions, investments, debuffs
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    
    work_path = Path(workdir).resolve()
    
    # Load alliance state
    alliances_path = work_path / "alliances.json"
    alliances = _read_json(alliances_path, {})
    
    # Load world state
    world_path = work_path / "world.json"
    world = _read_json(world_path, {})
    tick = int(world.get("tick", 0) or 0)
    
    conflicts = []
    decisions = []
    investments = {}
    debuffs = {}
    
    # Extract alliance data
    if isinstance(alliances, dict):
        alliance_map = alliances.get("alliances", {})
        if isinstance(alliance_map, dict):
            for alliance_id, alliance_data in alliance_map.items():
                if not isinstance(alliance_data, dict):
                    continue
                
                # Internal conflicts (resource allocation disputes)
                treasury = int(alliance_data.get("treasury", {}).get("total", 0) or 0)
                member_count = len(alliance_data.get("members", [])) if isinstance(alliance_data.get("members"), list) else 0
                
                if member_count > 0 and treasury < (member_count * 100):
                    conflicts.append({
                        "alliance_id": str(alliance_id),
                        "type": "resource_allocation",
                        "severity": "high" if treasury < (member_count * 50) else "medium",
                        "description": "Insufficient treasury for member needs",
                    })
                
                # Alliance-wide decisions (sacrifice mechanics)
                # Simplified: if treasury is low, alliance must decide to sacrifice
                if treasury < 500:
                    decisions.append({
                        "alliance_id": str(alliance_id),
                        "decision_type": "sacrifice",
                        "options": [
                            {"option": "sacrifice_research", "cost": "research_progress", "benefit": "treasury_boost"},
                            {"option": "sacrifice_war", "cost": "pvp_bonus", "benefit": "treasury_boost"},
                            {"option": "sacrifice_economy", "cost": "production_multiplier", "benefit": "treasury_boost"},
                        ],
                    })
                
                # Treasury investment tracking
                investments[str(alliance_id)] = {
                    "research": int(alliance_data.get("treasury", {}).get("invested_research", 0) or 0),
                    "war": int(alliance_data.get("treasury", {}).get("invested_war", 0) or 0),
                    "economy": int(alliance_data.get("treasury", {}).get("invested_economy", 0) or 0),
                }
                
                # Alliance-wide debuffs (bad decisions)
                # Simplified: if conflicts exist, apply debuff
                if conflicts:
                    debuffs[str(alliance_id)] = {
                        "type": "internal_conflict",
                        "severity": "high" if any(c.get("severity") == "high" for c in conflicts if c.get("alliance_id") == alliance_id) else "medium",
                        "effects": {
                            "pvp_bonus_multiplier": 0.9,  # 10% reduction
                            "production_multiplier": 0.95,  # 5% reduction
                        },
                    }
    
    return {
        "schema": "alliance_governance_v1",
        "tick": tick,
        "conflicts": conflicts,
        "decisions": decisions,
        "investments": investments,
        "debuffs": debuffs,
    }


def export_alliance_governance(
    *,
    repo_root: str | Path | None = None,
    workdir: str,
) -> Dict[str, Any]:
    """Export alliance governance to game/out/alliance_governance.json.
    
    Returns:
        dict with export_path, export_hash
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    else:
        repo_root = Path(repo_root).resolve()
    
    governance_data = compute_alliance_governance(workdir=workdir, repo_root=repo_root)
    
    # Write to game/out/alliance_governance.json
    out_dir = repo_root / "game" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    export_path = out_dir / "alliance_governance.json"
    
    export_json = canonical_dumps(governance_data)
    export_path.write_text(export_json + "\n", encoding="utf-8")
    
    # Calculate hash
    import hashlib
    export_hash = hashlib.sha256(export_json.encode("utf-8")).hexdigest()
    
    return {
        "export_path": str(export_path),
        "export_hash": export_hash,
    }
