"""Research Identity Impact System.

Research jako identity hráče - vliv na PvE / market / combat / DAO.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps


def get_research_identity(workdir: str, player_id: str) -> Dict[str, Any]:
    """Získat research identity hráče (branches + computed impact).
    
    Returns:
        {
            "branches": {group_id: choice},
            "identity_impact": {
                "market": {...},
                "pve": {...},
                "combat": {...},
                "dao": {...}
            }
        }
    """
    rp = Path(workdir) / "research.json"
    if not rp.exists():
        return {"branches": {}, "identity_impact": {}}
    
    try:
        doc = json.loads(rp.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return {"branches": {}, "identity_impact": {}}
    
    items = doc.get("items") if isinstance(doc, dict) else {}
    if not isinstance(items, dict):
        return {"branches": {}, "identity_impact": {}}
    
    st = items.get(str(player_id))
    if not isinstance(st, dict):
        return {"branches": {}, "identity_impact": {}}
    
    branches = st.get("branches") if isinstance(st.get("branches"), dict) else {}
    
    # Compute identity impact from branches
    identity_impact = _compute_identity_impact(workdir, branches)
    
    return {
        "branches": dict(branches) if isinstance(branches, dict) else {},
        "identity_impact": identity_impact,
    }


def _compute_identity_impact(workdir: str, branches: Dict[str, str]) -> Dict[str, Any]:
    """Vypočítat identity impact z research branches."""
    # Load enhanced research tree
    tree = _load_enhanced_tree(workdir)
    if not tree:
        return {}
    
    nodes = tree.get("nodes") if isinstance(tree, dict) else {}
    if not isinstance(nodes, dict):
        return {}
    
    # Aggregate impact from all active branches
    impact: Dict[str, Any] = {
        "market": {},
        "pve": {},
        "combat": {},
        "dao": {},
    }
    
    for branch_key, choice in branches.items():
        if not isinstance(branch_key, str) or not isinstance(choice, str):
            continue
        
        # Find node by branch key + choice
        node_id = f"{branch_key}_{choice}"
        node = nodes.get(node_id)
        if not isinstance(node, dict):
            continue
        
        node_impact = node.get("identity_impact")
        if not isinstance(node_impact, dict):
            continue
        
        # Merge impacts (additive for numeric values)
        for domain, domain_impact in node_impact.items():
            if not isinstance(domain_impact, dict):
                continue
            if domain not in impact:
                impact[domain] = {}
            
            for key, value in domain_impact.items():
                if isinstance(value, (int, float)):
                    # Numeric: additive
                    current = impact[domain].get(key, 0)
                    if isinstance(current, (int, float)):
                        impact[domain][key] = current + value
                    else:
                        impact[domain][key] = value
                elif isinstance(value, bool):
                    # Boolean: OR (if any branch enables it, it's enabled)
                    current = impact[domain].get(key, False)
                    impact[domain][key] = current or value
                else:
                    # Other: overwrite
                    impact[domain][key] = value
    
    return impact


def _load_enhanced_tree(workdir: str) -> Optional[Dict[str, Any]]:
    """Načíst enhanced research tree."""
    # Try repo root
    wd = Path(workdir)
    repo_root = wd
    for _ in range(5):
        cand = repo_root / "game" / "content" / "research" / "research_tree_enhanced_v1.json"
        if cand.exists():
            try:
                return json.loads(cand.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
                raise AssertionError("RESEARCH_IDENTITY_LOAD_FAILED") from e
        repo_root = repo_root.parent
    
    # Fallback: try relative
    cand = Path("game") / "content" / "research" / "research_tree_enhanced_v1.json"
    if cand.exists():
        try:
            return json.loads(cand.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            raise AssertionError("RESEARCH_IDENTITY_MODIFIERS_LOAD_FAILED") from e
    
    return None


def apply_research_identity_to_pve(
    workdir: str,
    player_id: str,
    *,
    base_loot_mult: float = 1.0,
    base_stat_mod: int = 0,
) -> Dict[str, Any]:
    """Aplikovat research identity impact na PvE outcome."""
    identity = get_research_identity(workdir, player_id)
    pve_impact = identity.get("identity_impact", {}).get("pve", {})
    
    loot_mult = float(base_loot_mult)
    stat_mod = int(base_stat_mod)
    
    # Apply multipliers (milli-based)
    loot_mult_milli = pve_impact.get("expedition_loot_mult_milli", 1000)
    loot_mult = loot_mult * (float(loot_mult_milli) / 1000.0)
    
    # Apply stat modifiers
    stat_mod += int(pve_impact.get("expedition_stat_mod", 0) or 0)
    stat_mod += int(pve_impact.get("dungeon_stat_mod", 0) or 0)
    
    # Research audit metrics: track identity impact applied (once per call, bounded by tick)
    # Fail-closed: record errors instead of swallowing
    try:
        import json
        from game.mvp.metrics import bump_stats_int, update_world_stats
        wpath = Path(workdir) / "world.json"
        wdoc = {"schema": "world_v0", "tick": 0, "stats": {}}
        if wpath.exists():
            wdoc = json.loads(wpath.read_text(encoding="utf-8"))
            if not isinstance(wdoc, dict):
                wdoc = {"schema": "world_v0", "tick": 0, "stats": {}}
        tick = int(wdoc.get("tick", 0) or 0)
        st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
        if not isinstance(st, dict):
            st = {}
        # Track only if identity has non-default impact (to avoid noise)
        if loot_mult != base_loot_mult or stat_mod != base_stat_mod:
            bump_stats_int(st, "identity_impact_applied_total", 1)
            update_world_stats(workdir, tick=int(tick), updates=st)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Record error instead of swallowing (audit metrics are enhancement, but errors should be logged)
        try:
            from game.mvp.tick_runner import _record_ops_error
            _record_ops_error(Path(workdir), {"tick": 0}, code="research_identity_metrics_failed", err=e)
        except (OSError, ValueError, TypeError, KeyError, ImportError) as e2:
            raise AssertionError("RESEARCH_IDENTITY_APPLY_FAILED") from e2
    
    return {
        "loot_mult": float(loot_mult),
        "stat_mod": int(stat_mod),
        "key_drop_chance_milli": int(pve_impact.get("key_drop_chance_milli", 1000) or 1000),
        "dungeon_clear_bonus_milli": int(pve_impact.get("dungeon_clear_bonus_milli", 1000) or 1000),
    }


def apply_research_identity_to_market(
    workdir: str,
    player_id: str,
    *,
    base_fee_bp: int = 0,
) -> Dict[str, Any]:
    """Aplikovat research identity impact na market operations."""
    identity = get_research_identity(workdir, player_id)
    market_impact = identity.get("identity_impact", {}).get("market", {})
    
    fee_reduction_bp = int(market_impact.get("accept_offer_fee_reduction_bp", 0) or 0)
    effective_fee_bp = max(0, int(base_fee_bp) - int(fee_reduction_bp))
    
    return {
        "fee_reduction_bp": int(fee_reduction_bp),
        "effective_fee_bp": int(effective_fee_bp),
        "bulk_trade_unlock": bool(market_impact.get("bulk_trade_unlock", False)),
        "trade_travel_reduction_ticks": int(market_impact.get("trade_travel_reduction_ticks", 0) or 0),
    }


def apply_research_identity_to_combat(
    workdir: str,
    player_id: str,
    *,
    base_attack: int = 0,
    base_defense: int = 0,
) -> Dict[str, Any]:
    """Aplikovat research identity impact na combat."""
    identity = get_research_identity(workdir, player_id)
    combat_impact = identity.get("identity_impact", {}).get("combat", {})
    
    attack_bonus_milli = int(combat_impact.get("attack_bonus_milli", 1000) or 1000)
    defense_bonus_milli = int(combat_impact.get("defense_bonus_milli", 1000) or 1000)
    
    attack = int(base_attack) * int(attack_bonus_milli) // 1000
    defense = int(base_defense) * int(defense_bonus_milli) // 1000
    
    return {
        "attack": int(attack),
        "defense": int(defense),
        "attack_bonus_milli": int(attack_bonus_milli),
        "defense_bonus_milli": int(defense_bonus_milli),
        "defense_first_strike": bool(combat_impact.get("defense_first_strike", False)),
        "first_strike_bonus": bool(combat_impact.get("first_strike_bonus", False)),
    }


def apply_research_identity_to_intel(
    workdir: str,
    player_id: str,
    *,
    base_travel_ticks: int = 0,
) -> Dict[str, Any]:
    """Aplikovat research identity impact na intel/scout operations."""
    identity = get_research_identity(workdir, player_id)
    intel_impact = identity.get("identity_impact", {}).get("intel", {})
    
    # Apply scout travel reduction
    travel_reduction = int(intel_impact.get("scout_travel_reduction_ticks", 0) or 0)
    travel_ticks = max(1, int(base_travel_ticks) - int(travel_reduction))

    # "Scouts I" research: reduce per-scout loss chance (milli, 500 = halve).
    scout_loss_reduction_milli = int(intel_impact.get("scout_loss_reduction_milli", 0) or 0)

    # Apply stat modifiers for expeditions
    expedition_stat_mod = int(intel_impact.get("expedition_stat_mod", 0) or 0)
    dungeon_stat_mod = int(intel_impact.get("dungeon_stat_mod", 0) or 0)

    # Map visibility radius
    visibility_radius = int(intel_impact.get("map_visibility_radius", 0) or 0)

    return {
        "travel_ticks": int(travel_ticks),
        "travel_reduction_ticks": int(travel_reduction),
        "scout_loss_reduction_milli": int(scout_loss_reduction_milli),
        "expedition_stat_mod": int(expedition_stat_mod),
        "dungeon_stat_mod": int(dungeon_stat_mod),
        "map_visibility_radius": int(visibility_radius),
    }


def apply_research_identity_to_dao(
    workdir: str,
    player_id: str,
) -> Dict[str, Any]:
    """Aplikovat research identity impact na DAO operations."""
    identity = get_research_identity(workdir, player_id)
    dao_impact = identity.get("identity_impact", {}).get("dao", {})
    
    voting_power_mult_milli = int(dao_impact.get("voting_power_mult_milli", 1000) or 1000)
    
    return {
        "voting_power_mult_milli": int(voting_power_mult_milli),
        "proposal_creation_unlock": bool(dao_impact.get("proposal_creation_unlock", False)),
    }
