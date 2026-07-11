"""Governance / depth surface v1 — DAO season-buff vote + PvP tease (read-only)."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional


_SCHEMA = "governance_surface_v1"


def build_governance_surface(
    *,
    world: Optional[Dict[str, Any]] = None,
    content_arc: Optional[Dict[str, Any]] = None,
    dao_proposals_count: int = 0,
    season_buff_vote: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    arc = content_arc if isinstance(content_arc, dict) else {}
    try:
        act = int(arc.get("act") or 1)
    except (TypeError, ValueError):
        act = 1

    sbv = season_buff_vote if isinstance(season_buff_vote, dict) else {}
    featured = sbv.get("featured") if isinstance(sbv.get("featured"), dict) else None

    pvp_enabled = str(os.environ.get("AURION_PVP_EXPERIMENT") or "").strip() in (
        "1",
        "true",
        "TRUE",
        "yes",
        "YES",
        "on",
        "ON",
    )

    chips: List[Dict[str, Any]] = []
    if sbv.get("visible") and featured:
        chips.append({
            "id": "season_buff_vote",
            "kind": "dao_vote",
            "label": "🗳️ Season buff",
            "label_key": "governance.seasonBuffLabel",
            "hint": str(featured.get("buff_summary") or sbv.get("detail") or ""),
            "open_modal": True,
        })
    elif act >= 3 and int(dao_proposals_count or 0) > 0:
        chips.append({
            "id": "dao_proposals",
            "kind": "dao",
            "label": "🗳️ DAO vote",
            "label_key": "governance.daoProposalsLabel",
            "hint": f"{int(dao_proposals_count)} active proposal{'s' if dao_proposals_count != 1 else ''}",
            "hint_key": "governance.daoProposalsHint",
            "hint_params": {"n": int(dao_proposals_count)},
            "api": "/api/dao/proposals",
        })
    elif act >= 3:
        chips.append({
            "id": "dao_tease",
            "kind": "dao",
            "label": "🗳️ DAO",
            "label_key": "governance.daoTeaseLabel",
            "hint": "Rule proposals appear in Act III",
            "hint_key": "governance.daoTeaseHint",
            "api": "/api/dao/proposals",
        })

    if act >= 3 and pvp_enabled:
        chips.append({
            "id": "pvp_experiment",
            "kind": "pvp",
            "label": "⚔️ PvP experiment",
            "label_key": "governance.pvpExperimentLabel",
            "hint": "Player vs player combat is enabled (beta)",
            "hint_key": "governance.pvpExperimentHint",
        })

    visible = bool((sbv.get("visible") and featured) or (act >= 3 and chips))
    headline = str(sbv.get("headline") or "") if sbv.get("visible") else None
    headline_key = None
    if not headline and act >= 3 and chips:
        headline = "Act III — meta systems"
        headline_key = "governance.act3Headline"

    return {
        "schema": _SCHEMA,
        "act": act,
        "visible": visible,
        "headline": headline,
        "headline_key": headline_key,
        "chips": chips,
        "season_buff_vote": sbv if sbv.get("visible") else None,
        "flags": {"pvp_experiment": bool(pvp_enabled)},
        "dao_proposals_count": int(dao_proposals_count or 0),
    }
