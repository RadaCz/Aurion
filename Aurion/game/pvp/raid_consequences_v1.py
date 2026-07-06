"""PvP Raid Consequences v1 - Explicit losses and gains (Game 1.1).

Extends raid resolution with:
- Explicit losses: units, morale, fatigue
- Explicit gains: loot, region pressure, intel
- Temporary debuffs (fatigue affects PvE efficiency)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps


def compute_raid_consequences(
    *,
    raid_result: Dict[str, Any],
    attacker_id: str,
    defender_id: str,
    tick: int,
) -> Dict[str, Any]:
    """Compute explicit consequences of a PvP raid.
    
    Args:
        raid_result: Result from raid resolution
        attacker_id: Attacker player ID
        defender_id: Defender player ID
        tick: Current tick
    
    Returns:
        dict with losses, gains, debuffs, intel
    """
    success = bool(raid_result.get("success", False))
    attacker_losses = raid_result.get("attacker_losses", {})
    defender_losses = raid_result.get("defender_losses", {})
    loot = raid_result.get("loot", {})
    
    # Explicit losses
    losses = {
        "attacker": {
            "units": attacker_losses,
            "morale": 10 if success else 20,  # Success costs less morale
            "fatigue": 5 if success else 15,  # Failure is more exhausting
        },
        "defender": {
            "units": defender_losses,
            "morale": 20 if not success else 10,  # Defense success costs less
            "fatigue": 15 if not success else 5,
        },
    }
    
    # Explicit gains
    gains = {
        "attacker": {
            "loot": loot,
            "region_pressure": 10 if success else 0,  # Only on success
            "intel_on_enemy": {
                "defender_id": defender_id,
                "defender_units": defender_losses,
                "defender_morale": losses["defender"]["morale"],
            } if success else {},
        },
        "defender": {
            "loot": {},
            "region_pressure": 0,
            "intel_on_enemy": {
                "attacker_id": attacker_id,
                "attacker_units": attacker_losses,
                "attacker_morale": losses["attacker"]["morale"],
            } if not success else {},
        },
    }
    
    # Temporary debuffs (fatigue affects PvE efficiency)
    debuffs = {
        "attacker": {
            "fatigue_ticks": losses["attacker"]["fatigue"],
            "pve_efficiency_multiplier": max(0.5, 1.0 - (losses["attacker"]["fatigue"] / 100.0)),
            "expires_tick": tick + losses["attacker"]["fatigue"],
        },
        "defender": {
            "fatigue_ticks": losses["defender"]["fatigue"],
            "pve_efficiency_multiplier": max(0.5, 1.0 - (losses["defender"]["fatigue"] / 100.0)),
            "expires_tick": tick + losses["defender"]["fatigue"],
        },
    }
    
    return {
        "schema": "pvp_raid_consequences_v1",
        "tick": tick,
        "success": success,
        "losses": losses,
        "gains": gains,
        "debuffs": debuffs,
    }


def export_pvp_consequences(
    *,
    repo_root: Optional[Path] = None,
    workdir: str,
    raid_result: Dict[str, Any],
    attacker_id: str,
    defender_id: str,
    tick: int,
) -> Dict[str, Any]:
    """Export PvP consequences to game/out/pvp_consequences.json.
    
    Returns:
        dict with export_path, export_hash
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    
    consequences = compute_raid_consequences(
        raid_result=raid_result,
        attacker_id=attacker_id,
        defender_id=defender_id,
        tick=tick,
    )
    
    # Write to game/out/pvp_consequences.json
    out_dir = repo_root / "game" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    export_path = out_dir / "pvp_consequences.json"
    
    export_json = canonical_dumps(consequences)
    export_path.write_text(export_json + "\n", encoding="utf-8")
    
    # Calculate hash
    import hashlib
    export_hash = hashlib.sha256(export_json.encode("utf-8")).hexdigest()
    
    return {
        "export_path": str(export_path),
        "export_hash": export_hash,
    }
