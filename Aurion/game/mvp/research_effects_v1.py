"""Research Effects v1 - SSOT helper for reading research effects from research.json.

This module provides deterministic, fail-closed access to research effects
stored in research.json. Effects are applied via hooks in tick_runner when
world_config.research.enable_effect_hooks is True.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


def _read_json(p: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    """Read JSON file with fail-closed fallback."""
    if not p.exists():
        return dict(default)
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return dict(default)
    return obj if isinstance(obj, dict) else dict(default)


def load_research_effects(workdir: str, player_id: str) -> Dict[str, Any]:
    """Load research effects for a player from research.json.
    
    Args:
        workdir: game workdir path
        player_id: player ID
    
    Returns:
        dict with effects (e.g., {"production_mult_milli": 1100, ...})
        Returns empty dict {} if no effects found (fail-closed).
    """
    pid = str(player_id)
    if not pid:
        return {}
    
    rp = Path(workdir) / "research.json"
    doc = _read_json(rp, {"schema": "research_v1", "items": {}})
    items = doc.get("items") if isinstance(doc.get("items"), dict) else {}
    if not isinstance(items, dict):
        return {}
    
    st = items.get(pid) if isinstance(items, dict) else {}
    if not isinstance(st, dict):
        return {}
    
    effects = st.get("effects") if isinstance(st.get("effects"), dict) else {}
    if not isinstance(effects, dict):
        return {}
    
    # Return copy to avoid mutation
    return dict(effects)


def get_effect_int(effects: Dict[str, Any], key: str, default: int) -> int:
    """Get integer effect value with default fallback.
    
    Args:
        effects: effects dict from load_research_effects
        key: effect key (e.g., "production_mult_milli", "market_fee_reduction_bp")
        default: default value if key not found or invalid
    
    Returns:
        integer value (deterministic, fail-closed)
    """
    if not isinstance(effects, dict):
        return int(default)
    
    val = effects.get(key)
    if val is None:
        return int(default)
    
    try:
        return int(val)
    except (ValueError, TypeError):
        return int(default)
