"""Expedition D&D Mode v1 - deterministic node-driven state machine.

When world_config.pve.dd_mode is True, expeditions use a node graph instead of
the ALPHA step-based system. This provides explicit key faucet rules and
deterministic choices without RNG.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps


def _repo_root() -> Path:
    """Return repo root path."""
    return Path(__file__).resolve().parents[2]


def _nodes_path() -> Path:
    """Return path to expedition_nodes_v1.json."""
    return _repo_root() / "game" / "content" / "expeditions" / "expedition_nodes_v1.json"


def load_nodes() -> Dict[str, Any]:
    """Load expedition node graph from content file."""
    p = _nodes_path()
    if not p.exists():
        return {"schema": "expedition_nodes_v1", "version": 1, "tiers": {}}
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"schema": "expedition_nodes_v1", "version": 1, "tiers": {}}
    if not isinstance(doc, dict):
        return {"schema": "expedition_nodes_v1", "version": 1, "tiers": {}}
    return doc


def normalize_run_state(run: Any) -> Dict[str, Any]:
    """Normalize and validate a run state dict."""
    if not isinstance(run, dict):
        return {
            "expedition_id": "",
            "owner_id": "",
            "tier": "t1",
            "status": "PENDING",
            "current_node": "",
            "start_tick": 0,
            "history": [],
        }
    return {
        "expedition_id": str(run.get("expedition_id") or ""),
        "owner_id": str(run.get("owner_id") or ""),
        "tier": str(run.get("tier") or "t1"),
        "status": str(run.get("status") or "PENDING"),
        "current_node": str(run.get("current_node") or ""),
        "start_tick": int(run.get("start_tick") or 0),
        "history": list(run.get("history") or []) if isinstance(run.get("history"), list) else [],
    }


def create_run(expedition_id: str, owner_id: str, tier: str, start_tick: int) -> Dict[str, Any]:
    """Create a new DD expedition run.
    
    Args:
        expedition_id: unique expedition instance ID
        owner_id: player ID
        tier: "t1", "t2", or "t3"
        start_tick: tick when run starts
    
    Returns:
        normalized run dict
    """
    nodes_doc = load_nodes()
    tiers = nodes_doc.get("tiers") if isinstance(nodes_doc.get("tiers"), dict) else {}
    tier_data = tiers.get(tier) if isinstance(tiers, dict) else {}
    start_node = str(tier_data.get("start_node") or "") if isinstance(tier_data, dict) else ""
    
    if not start_node:
        raise AssertionError(f"EXPEDITION_DD_INVALID_TIER: tier {tier} has no start_node")
    
    return {
        "expedition_id": str(expedition_id),
        "owner_id": str(owner_id),
        "tier": str(tier),
        "status": "ACTIVE",
        "current_node": start_node,
        "start_tick": int(start_tick),
        "history": [],
    }


def apply_choice(run: Dict[str, Any], choice_id: str, *, tick: int) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Apply a choice to a run and return updated run + emitted effects.
    
    Args:
        run: normalized run dict
        choice_id: choice ID (e.g., "A", "B")
        tick: current tick
    
    Returns:
        (updated_run, effects_list)
    
    Effects are data-only dicts:
        {"type": "grant_resources", "wood": 10, ...}
        {"type": "grant_item", "item_id": "...", "qty": 1}
        {"type": "injury", "ticks": 3}
        {"type": "battle_npc", "tier": 1}
    """
    run_n = normalize_run_state(run)
    nodes_doc = load_nodes()
    tiers = nodes_doc.get("tiers") if isinstance(nodes_doc.get("tiers"), dict) else {}
    tier_data = tiers.get(run_n["tier"]) if isinstance(tiers, dict) else {}
    nodes_map = tier_data.get("nodes") if isinstance(tier_data, dict) else {}
    
    if not isinstance(nodes_map, dict):
        raise AssertionError(f"EXPEDITION_DD_INVALID_TIER: tier {run_n['tier']} has no nodes")
    
    current_node_id = str(run_n.get("current_node") or "")
    node = nodes_map.get(current_node_id) if isinstance(nodes_map, dict) else {}
    
    if not isinstance(node, dict):
        raise AssertionError(f"EXPEDITION_DD_NODE_NOT_FOUND: node {current_node_id}")
    
    choices = node.get("choices") if isinstance(node.get("choices"), list) else []
    choice = None
    for ch in choices:
        if isinstance(ch, dict) and str(ch.get("id") or "") == str(choice_id):
            choice = ch
            break
    
    if not choice:
        raise AssertionError(f"EXPEDITION_DD_CHOICE_INVALID: choice {choice_id} not found in node {current_node_id}")
    
    # Extract effects
    effects_raw = choice.get("effects") if isinstance(choice.get("effects"), list) else []
    effects: List[Dict[str, Any]] = []
    for eff in effects_raw:
        if isinstance(eff, dict):
            effects.append(dict(eff))
    
    # Determine next node
    next_node = str(choice.get("next") or "")
    
    # Update run
    run_new = dict(run_n)
    run_new["current_node"] = next_node if next_node else current_node_id
    
    # Append to history (bounded to 200)
    history = list(run_new.get("history") or [])
    history.append({
        "tick": int(tick),
        "node_id": current_node_id,
        "choice_id": str(choice_id),
        "next_node": next_node,
    })
    if len(history) > 200:
        history = history[-200:]
    run_new["history"] = history
    
    # Check if terminal (no choices or next is empty)
    if next_node:
        next_node_obj = nodes_map.get(next_node) if isinstance(nodes_map, dict) else {}
        next_choices = next_node_obj.get("choices") if isinstance(next_node_obj, dict) else []
        if not isinstance(next_choices, list) or len(next_choices) == 0:
            run_new["status"] = "RESOLVED"
    else:
        run_new["status"] = "RESOLVED"
    
    return run_new, effects


def _state_path(workdir: str) -> Path:
    """Return path to DD state file (prefers ops/, falls back to workdir root)."""
    wd = Path(workdir)
    ops_path = wd / "ops" / "expedition_dd_state.json"
    if (wd / "ops").exists() and (wd / "ops").is_dir():
        return ops_path
    return wd / "expedition_dd_state.json"


def load_dd_state(workdir: str) -> Dict[str, Any]:
    """Load DD expedition state from file."""
    p = _state_path(str(workdir))
    if not p.exists():
        return {"schema": "expedition_dd_state_v1", "runs": {}}
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"schema": "expedition_dd_state_v1", "runs": {}}
    if not isinstance(doc, dict):
        return {"schema": "expedition_dd_state_v1", "runs": {}}
    runs = doc.get("runs") if isinstance(doc.get("runs"), dict) else {}
    return {
        "schema": "expedition_dd_state_v1",
        "runs": runs if isinstance(runs, dict) else {},
    }


def save_dd_state(workdir: str, doc: Dict[str, Any]) -> None:
    """Save DD expedition state to file (canonical JSON, atomic write)."""
    p = _state_path(str(workdir))
    p.parent.mkdir(parents=True, exist_ok=True)
    
    # Normalize: ensure runs is a dict with sorted keys
    runs = doc.get("runs") if isinstance(doc.get("runs"), dict) else {}
    if not isinstance(runs, dict):
        runs = {}
    
    doc_norm = {
        "schema": "expedition_dd_state_v1",
        "runs": runs,
    }
    
    # Atomic write with canonical JSON
    tmp = p.with_suffix(p.suffix + ".tmp")
    try:
        tmp.write_text(canonical_dumps(doc_norm) + "\n", encoding="utf-8")
        tmp.replace(p)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError(f"EXPEDITION_DD_STATE_WRITE_FAILED: {e}") from e
