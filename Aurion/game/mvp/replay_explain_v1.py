"""Replay Explain v1 - deterministic battle report explanations.

This module provides structured explanations for battle reports derived from
existing replay data. It is read-only and deterministic.
"""

from __future__ import annotations

from typing import Any, Dict, List


def _int0(v: Any) -> int:
    try:
        return int(v or 0)
    except (ValueError, TypeError):
        return 0


def _safe_str(v: Any) -> str:
    return str(v) if v is not None else ""


def explain_battle_report(report: Dict[str, Any], *, replay_obj: Dict[str, Any]) -> Dict[str, Any]:
    """Generate deterministic explanation for a battle report.
    
    Args:
        report: battle report dict (includes fields like winner, reason, why, etc.)
        replay_obj: battle_replay dict (includes phases, outcome, etc.)
    
    Returns:
        dict with schema replay_explain_v1
    """
    if not isinstance(report, dict):
        return {
            "schema": "replay_explain_v1",
            "kind": "combat",
            "tick": 0,
            "event_id": None,
            "summary": {"winner": "UNKNOWN", "reason": "invalid_report", "top_factors": []},
            "timeline": [],
            "inputs": {},
            "map_impacts": [],
        }

    # v38: pass through belief-grade map impacts, if present
    map_impacts = report.get("map_impacts")
    if not isinstance(map_impacts, list):
        map_impacts = []
    
    if not isinstance(replay_obj, dict):
        replay_obj = {}
    
    # Extract basic info
    tick = _int0(report.get("tick") or report.get("resolve_tick") or 0)
    event_id = _safe_str(report.get("event_id") or report.get("id") or "")
    winner = _safe_str(report.get("winner") or replay_obj.get("outcome", {}).get("winner") or "UNKNOWN")
    reason = _safe_str(report.get("reason") or replay_obj.get("outcome", {}).get("reason") or "")
    
    # Extract inputs from report
    why = report.get("why") if isinstance(report.get("why"), dict) else {}
    attack_total = _int0(why.get("attack_total") or report.get("attack_total") or 0)
    defense_total = _int0(why.get("defense_total") or report.get("defense_total") or 0)
    wall_level = _int0(why.get("wall_level") or report.get("wall_level") or 0)
    defense_bonus_from_wall = _int0(why.get("defense_bonus_from_wall") or 0)
    
    attacker_tactic = _safe_str(report.get("attacker_tactic") or replay_obj.get("attacker", {}).get("tactic") or "")
    defender_tactic = _safe_str(report.get("defender_tactic") or replay_obj.get("defender", {}).get("tactic") or "")
    
    distance = _int0(report.get("distance") or 0)
    travel_ticks = _int0(report.get("travel_ticks") or 0)
    
    # Build top factors
    top_factors: List[Dict[str, Any]] = []
    
    if attack_total > 0:
        top_factors.append({
            "factor": "attack_power",
            "value": int(attack_total),
            "note": "Total attack power",
        })
    
    if defense_total > 0:
        top_factors.append({
            "factor": "defense_power",
            "value": int(defense_total),
            "note": "Total defense power",
        })
    
    if defense_bonus_from_wall > 0:
        top_factors.append({
            "factor": "wall_bonus",
            "value": int(defense_bonus_from_wall),
            "note": f"Defense bonus from wall level {wall_level}",
        })
    
    if attacker_tactic:
        top_factors.append({
            "factor": "attacker_tactic",
            "value": attacker_tactic,
            "note": "Attacker's chosen tactic",
        })
    
    if defender_tactic:
        top_factors.append({
            "factor": "defender_tactic",
            "value": defender_tactic,
            "note": "Defender's chosen tactic",
        })
    
    # Build timeline from replay phases
    timeline: List[Dict[str, Any]] = []
    phases = replay_obj.get("phases") if isinstance(replay_obj.get("phases"), list) else []
    
    for idx, phase in enumerate(phases):
        if not isinstance(phase, dict):
            continue
        
        phase_num = _int0(phase.get("phase") or phase.get("round") or idx)
        atk_state = phase.get("attacker") if isinstance(phase.get("attacker"), dict) else {}
        def_state = phase.get("defender") if isinstance(phase.get("defender"), dict) else {}
        
        # Extract phase-level stats
        atk_hp = _int0(atk_state.get("hp") or atk_state.get("morale") or 0)
        def_hp = _int0(def_state.get("hp") or def_state.get("morale") or 0)
        
        note = _safe_str(phase.get("note") or phase.get("summary") or "")
        if not note and phase.get("events"):
            # Try to summarize events
            evs = phase.get("events") if isinstance(phase.get("events"), list) else []
            if evs:
                note = f"{len(evs)} event(s)"
        
        timeline.append({
            "phase": int(phase_num),
            "atk": {
                "hp": int(atk_hp),
                "power": _int0(atk_state.get("power") or 0),
            },
            "def": {
                "hp": int(def_hp),
                "power": _int0(def_state.get("power") or 0),
            },
            "note": note,
        })
    
    # If no phases, create a single summary entry
    if not timeline:
        outcome = replay_obj.get("outcome") if isinstance(replay_obj.get("outcome"), dict) else {}
        losses = outcome.get("losses") if isinstance(outcome.get("losses"), dict) else {}
        atk_losses = losses.get("attacker") if isinstance(losses.get("attacker"), dict) else {}
        def_losses = losses.get("defender") if isinstance(losses.get("defender"), dict) else {}
        
        timeline.append({
            "phase": 0,
            "atk": {
                "hp": 0,
                "power": int(attack_total),
                "losses": dict(atk_losses) if atk_losses else {},
            },
            "def": {
                "hp": 0,
                "power": int(defense_total),
                "losses": dict(def_losses) if def_losses else {},
            },
            "note": reason or "Battle resolved",
        })
    
    summary = {
        "winner": winner.upper() if winner else "UNKNOWN",
        "reason": reason,
        "top_factors": top_factors[:5],  # Limit to top 5
    }
    
    inputs = {
        "attack_total": int(attack_total),
        "defense_total": int(defense_total),
        "wall_level": int(wall_level),
        "tactics": {
            "attacker": attacker_tactic,
            "defender": defender_tactic,
        },
        "distance": int(distance),
        "travel_ticks": int(travel_ticks),
    }
    
    return {
        "schema": "replay_explain_v1",
        "kind": "combat",
        "tick": int(tick),
        "event_id": event_id if event_id else None,
        "summary": summary,
        "timeline": timeline,
        "inputs": inputs,
        "map_impacts": map_impacts,
    }


def write_replay_explain(workdir: str, *, report: Dict[str, Any], replay_obj: Dict[str, Any]) -> Dict[str, Any]:
    """Write replay explanation to ops/replay_explain/ and return explain_ref.
    
    Args:
        workdir: game workdir path
        report: battle report dict
        replay_obj: battle_replay dict
    
    Returns:
        dict with path and sha256 keys
    """
    from pathlib import Path
    from aurion_core.canonical_json import canonical_dumps, canonical_hash
    
    wd = Path(workdir)
    ops_dir = wd / "ops" / "replay_explain"
    ops_dir.mkdir(parents=True, exist_ok=True)
    
    # Generate explanation
    explain = explain_battle_report(report, replay_obj=replay_obj)
    
    # Determine stable filename
    event_id = _safe_str(report.get("event_id") or report.get("id") or "")
    if not event_id:
        # Fallback: use tick + hash of report
        from aurion_core.canonical_json import canonical_hash
        tick = _int0(report.get("tick") or 0)
        report_str = canonical_dumps(report)
        event_id = f"tick_{tick}_{canonical_hash(report_str)[:8]}"
    
    filename = f"combat_{event_id}.json"
    expl_path = ops_dir / filename
    
    # Write canonical JSON
    expl_bytes = (canonical_dumps(explain) + "\n").encode("utf-8")
    expl_path.write_bytes(expl_bytes)
    
    # Compute sha256 of canonical bytes (consistent with tick_runner pattern)
    from aurion_core.canonical_json import canonical_hash
    expl_sha = canonical_hash(explain)
    
    # Return explain_ref
    return {
        "path": str(expl_path.relative_to(wd)).replace("\\", "/"),
        "sha256": expl_sha,
    }
