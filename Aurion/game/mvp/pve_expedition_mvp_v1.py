"""PvE Expedition MVP v1 - E2E wrapper for expedition_dd_v1.py (D2).

Exports to game/out/pve_last_run.json with audit trail.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps

from game.mvp.expedition_dd_v1 import (
    create_run,
    apply_choice,
    normalize_run_state,
)


def _write_pve_audit_error(work_path: Path, code: str, error: str, expedition_id: str) -> None:
    """Write PvE audit error to SSOT log."""
    audit_path = work_path / "ops" / "pve_errors.jsonl"
    try:
        audit_path.parent.mkdir(parents=True, exist_ok=True)
        event = {
            "code": code,
            "error": str(error),
            "expedition_id": expedition_id,
        }
        with open(audit_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(canonical_dumps(event) + "\n")
    except (OSError, UnicodeDecodeError, ValueError, TypeError):
        # Last resort: can't write audit, but don't crash
        return


def run_expedition_mvp(
    *,
    repo_root: Optional[Path] = None,
    workdir: Path,
    expedition_id: str,
    owner_id: str,
    tier: str = "t1",
    start_tick: int = 0,
    choices: Optional[list[str]] = None,
) -> Dict[str, Any]:
    """Run PvE expedition E2E and export to game/out/pve_last_run.json (MVP 1.0).
    
    Args:
        repo_root: Repository root (default: resolve from this file)
        workdir: Game workdir
        expedition_id: Unique expedition instance ID
        owner_id: Player ID
        tier: Expedition tier ("t1", "t2", or "t3")
        start_tick: Tick when expedition starts
        choices: List of choice IDs to apply (e.g., ["A", "B", "A"])
    
    Returns:
        dict with keys: expedition_id, status, final_node, effects, export_path, export_hash
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    
    if choices is None:
        choices = []
    
    work_path = Path(workdir).resolve()
    
    try:
        # Create expedition run
        run = create_run(expedition_id, owner_id, tier, start_tick)
        
        # Apply choices sequentially
        all_effects = []
        for choice_id in choices:
            try:
                run, effects = apply_choice(run, choice_id, tick=start_tick)
                all_effects.extend(effects)
            except (AssertionError, ValueError, TypeError, KeyError) as e:
                error_msg = f"Failed to apply choice {choice_id}: {e}"
                _write_pve_audit_error(work_path, "EXPEDITION_CHOICE_FAIL", error_msg, expedition_id)
                # Continue with current state
                break
        
        # Normalize final state
        run_final = normalize_run_state(run)
        
        # Create export data
        export_data = {
            "schema": "pve_expedition_mvp_v1",
            "expedition_id": expedition_id,
            "owner_id": owner_id,
            "tier": tier,
            "status": run_final["status"],
            "current_node": run_final["current_node"],
            "start_tick": start_tick,
            "final_tick": start_tick + len(choices),
            "choices_applied": choices,
            "effects": all_effects,
            "history": run_final["history"],
        }
        
        # Write to game/out/pve_last_run.json
        out_dir = repo_root / "game" / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        export_path = out_dir / "pve_last_run.json"
        
        export_json = canonical_dumps(export_data)
        export_path.write_text(export_json + "\n", encoding="utf-8")
        
        # Calculate hash
        import hashlib
        export_hash = hashlib.sha256(export_json.encode("utf-8")).hexdigest()
        
        return {
            "expedition_id": expedition_id,
            "status": run_final["status"],
            "final_node": run_final["current_node"],
            "effects": all_effects,
            "export_path": str(export_path),
            "export_hash": export_hash,
        }
        
    except (AssertionError, ValueError, TypeError, KeyError, OSError) as e:
        error_msg = f"Expedition run failed: {e}"
        _write_pve_audit_error(work_path, "EXPEDITION_RUN_FAIL", error_msg, expedition_id)
        raise


def resolve_expedition_mvp(
    *,
    repo_root: Optional[Path] = None,
    workdir: Path,
    expedition_id: str,
    owner_id: str,
    tier: str = "t1",
    start_tick: int = 0,
    choice_id: str,
) -> Dict[str, Any]:
    """Resolve single expedition choice and export (MVP 1.0).
    
    This is a convenience wrapper for single-choice resolution.
    """
    return run_expedition_mvp(
        repo_root=repo_root,
        workdir=workdir,
        expedition_id=expedition_id,
        owner_id=owner_id,
        tier=tier,
        start_tick=start_tick,
        choices=[choice_id],
    )
