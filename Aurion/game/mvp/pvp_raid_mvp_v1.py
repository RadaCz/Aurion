"""PvP Raid MVP v1 - E2E wrapper for raids.py (D3).

Exports to game/out/pvp_last_raid.json with audit trail.
Loot invariants: no negative, caps enforced.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps

from game.mvp.raids import _resolve_raid_io, RaidError


def _write_raid_audit_error(work_path: Path, code: str, error: str, raid_id: str) -> None:
    """Write raid audit error to SSOT log."""
    audit_path = work_path / "ops" / "pvp_raid_errors.jsonl"
    try:
        audit_path.parent.mkdir(parents=True, exist_ok=True)
        event = {
            "code": code,
            "error": str(error),
            "raid_id": raid_id,
        }
        with open(audit_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(canonical_dumps(event) + "\n")
    except (OSError, UnicodeDecodeError, ValueError, TypeError):
        # Last resort: can't write audit, but don't crash
        return


def _enforce_loot_invariants(loot: Dict[str, Any]) -> Dict[str, Any]:
    """Enforce loot invariants: no negative, caps.
    
    Args:
        loot: Loot dict with resources/items
    
    Returns:
        Normalized loot dict with invariants enforced
    """
    normalized = {}
    
    # Resources: no negative, cap at reasonable max
    if "resources" in loot and isinstance(loot["resources"], dict):
        resources = {}
        for key, value in loot["resources"].items():
            if isinstance(value, (int, float)):
                # No negative
                value = max(0, int(value))
                # Cap at 1M per resource type
                value = min(value, 1_000_000)
                resources[str(key)] = value
        normalized["resources"] = resources
    
    # Items: ensure list of strings
    if "items" in loot:
        items = loot["items"]
        if isinstance(items, list):
            normalized["items"] = [str(item) for item in items if item]
        else:
            normalized["items"] = []
    else:
        normalized["items"] = []
    
    return normalized


def run_raid_mvp(
    *,
    repo_root: Optional[Path] = None,
    workdir: Path,
    raid_id: str,
    attacker_vid: str,
    defender_vid: str,
    attacker_id: str,
    unit_counts: Dict[str, int],
    tick: int = 0,
    travel_ticks: int = 1,
    travel_ticks_base: int = 1,
    travel_ticks_after_scout: int = 1,
    travel_ticks_speed: int = 1000,
    sink_bp: int = 0,
    sink_mult_bp: int = 0,
    loot_eff_bonus_bp: int = 0,
    loot_per_power: int = 100,
) -> Dict[str, Any]:
    """Run PvP raid E2E and export to game/out/pvp_last_raid.json (MVP 1.0).
    
    Args:
        repo_root: Repository root (default: resolve from this file)
        workdir: Game workdir
        raid_id: Unique raid instance ID
        attacker_vid: Attacker village ID
        defender_vid: Defender village ID
        attacker_id: Attacker player ID
        unit_counts: Dict of unit_id -> count for attacking units
        tick: Current tick
        travel_ticks: Travel time in ticks
        travel_ticks_base: Base travel time
        travel_ticks_after_scout: Travel time after scout
        travel_ticks_speed: Travel speed multiplier (milli)
        sink_bp: Sink base points (milli)
        sink_mult_bp: Sink multiplier (milli)
        loot_eff_bonus_bp: Loot efficiency bonus (milli)
        loot_per_power: Loot per power unit
    
    Returns:
        dict with keys: raid_id, result, loot, export_path, export_hash
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    
    work_path = Path(workdir).resolve()
    
    try:
        # Resolve raid
        raid_result = _resolve_raid_io(
            workdir=str(workdir),
            attacker_vid=attacker_vid,
            defender_vid=defender_vid,
            attacker_id=attacker_id,
            unit_counts=unit_counts,
            tick=tick,
            travel_ticks=travel_ticks,
            travel_ticks_base=travel_ticks_base,
            travel_ticks_after_scout=travel_ticks_after_scout,
            travel_ticks_speed=travel_ticks_speed,
            sink_bp=sink_bp,
            sink_mult_bp=sink_mult_bp,
            loot_eff_bonus_bp=loot_eff_bonus_bp,
            loot_per_power=loot_per_power,
        )
        
        # Extract loot and enforce invariants
        loot_raw = raid_result.get("loot", {})
        loot_normalized = _enforce_loot_invariants(loot_raw)
        
        # Create export data
        export_data = {
            "schema": "pvp_raid_mvp_v1",
            "raid_id": raid_id,
            "attacker_vid": attacker_vid,
            "defender_vid": defender_vid,
            "attacker_id": attacker_id,
            "tick": tick,
            "result": raid_result.get("result", "UNKNOWN"),
            "loot": loot_normalized,
            "attacker_losses": raid_result.get("attacker_losses", {}),
            "defender_losses": raid_result.get("defender_losses", {}),
            "travel_ticks": travel_ticks,
        }
        
        # Write to game/out/pvp_last_raid.json
        out_dir = repo_root / "game" / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        export_path = out_dir / "pvp_last_raid.json"
        
        export_json = canonical_dumps(export_data)
        export_path.write_text(export_json + "\n", encoding="utf-8")
        
        # Calculate hash
        export_hash = hashlib.sha256(export_json.encode("utf-8")).hexdigest()
        
        # Export PvP consequences (Game 1.1)
        try:
            from game.pvp.raid_consequences_v1 import export_pvp_consequences
            defender_id = str(raid_result.get("report", {}).get("defender_village_id", ""))
            consequences_result = export_pvp_consequences(
                repo_root=repo_root,
                workdir=workdir,
                raid_result=raid_result,
                attacker_id=attacker_id,
                defender_id=defender_id,
                tick=tick,
            )
        except (OSError, ValueError, TypeError, KeyError, ImportError) as e:
            # Consequences export is optional, don't fail raid
            import sys
            sys.stderr.write(f"[AURION][pvp_raid] consequences_export_failed: {type(e).__name__}: {e}\n")
        
        return {
            "raid_id": raid_id,
            "result": raid_result.get("result", "UNKNOWN"),
            "loot": loot_normalized,
            "export_path": str(export_path),
            "export_hash": export_hash,
        }
        
    except (RaidError, AssertionError, ValueError, TypeError, KeyError, OSError) as e:
        error_msg = f"Raid resolution failed: {e}"
        _write_raid_audit_error(work_path, "RAID_RESOLVE_FAIL", error_msg, raid_id)
        raise
