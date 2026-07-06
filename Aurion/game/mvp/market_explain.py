"""Market explain functions (v1).

Purpose
-------
Provide deterministic explanations for market operations, especially war-related mechanics.

This module is SSOT for market explain outputs. It MUST be deterministic and must not
read wall-clock time or randomness.
"""

from __future__ import annotations

from typing import Any, Dict


def explain_market_error(error_code: str, error_detail: str = "", meta: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Generate deterministic explanation for a market error.
    
    Args:
        error_code: MarketError code (e.g., "war_embargo", "war_tax_applied")
        error_detail: Optional detail string
        meta: Optional metadata dict (e.g., {"war_id": "...", "war_tax_bps": 500})
    
    Returns:
        dict with schema market_explain_v1
    """
    if not meta:
        meta = {}
    
    explain: Dict[str, Any] = {
        "schema": "market_explain_v1",
        "error_code": str(error_code),
        "error_detail": str(error_detail),
        "summary": "",
        "context": {},
    }
    
    # War embargo explanation
    if error_code == "war_embargo":
        explain["summary"] = "Trade blocked: Active war between parties"
        explain["context"] = {
            "reason": "war_embargo",
            "war_id": str(meta.get("war_id", "")),
            "message": "Trading with enemies during active war is blocked.",
        }
    elif error_code == "alliance_war_embargo":
        explain["summary"] = "Trade blocked: Active alliance war"
        explain["context"] = {
            "reason": "alliance_war_embargo",
            "war_id": str(meta.get("war_id", "")),
            "message": "Trading between warring alliances is blocked.",
        }
    elif error_code == "war_tax_applied" or "war_tax" in error_code.lower():
        war_tax_bps = int(meta.get("war_tax_bps", 0))
        war_tax_total = int(meta.get("war_tax_total", 0))
        explain["summary"] = f"War tax applied: {war_tax_bps} bps (total: {war_tax_total})"
        explain["context"] = {
            "reason": "war_tax",
            "war_tax_bps": war_tax_bps,
            "war_tax_total": war_tax_total,
            "message": f"Additional {war_tax_bps} basis points fee due to active war.",
        }
    elif error_code == "alliance_war_tax_applied":
        alliance_war_tax_bps = int(meta.get("alliance_war_tax_bps", 0))
        alliance_war_tax_total = int(meta.get("alliance_war_tax_total", 0))
        explain["summary"] = f"Alliance war tax applied: {alliance_war_tax_bps} bps (total: {alliance_war_tax_total})"
        explain["context"] = {
            "reason": "alliance_war_tax",
            "alliance_war_tax_bps": alliance_war_tax_bps,
            "alliance_war_tax_total": alliance_war_tax_total,
            "message": f"Additional {alliance_war_tax_bps} basis points fee due to active alliance war.",
        }
    else:
        # Generic error explanation
        explain["summary"] = f"Market error: {error_code}"
        explain["context"] = {
            "reason": error_code,
            "message": error_detail or f"Market operation failed: {error_code}",
        }
    
    return explain


def explain_market_trade_result(result: Dict[str, Any]) -> Dict[str, Any]:
    """Generate deterministic explanation for a successful market trade.
    
    Args:
        result: Market accept_offer result dict (includes war_tax fields if applicable)
    
    Returns:
        dict with schema market_explain_v1
    """
    explain: Dict[str, Any] = {
        "schema": "market_explain_v1",
        "error_code": None,
        "summary": "Trade completed successfully",
        "context": {},
    }
    
    # Check for war tax in result
    war_tax_bps = int(result.get("war_tax_bps", 0))
    war_tax_total = int(result.get("war_tax_total", 0))
    alliance_war_tax_bps = int(result.get("alliance_war_tax_bps", 0))
    alliance_war_tax_total = int(result.get("alliance_war_tax_total", 0))
    
    notes = []
    if war_tax_bps > 0:
        notes.append(f"War tax: {war_tax_bps} bps ({war_tax_total} total)")
    if alliance_war_tax_bps > 0:
        notes.append(f"Alliance war tax: {alliance_war_tax_bps} bps ({alliance_war_tax_total} total)")
    
    if notes:
        explain["summary"] = f"Trade completed with war fees: {'; '.join(notes)}"
        explain["context"] = {
            "war_tax_applied": war_tax_bps > 0,
            "war_tax_bps": war_tax_bps,
            "war_tax_total": war_tax_total,
            "alliance_war_tax_applied": alliance_war_tax_bps > 0,
            "alliance_war_tax_bps": alliance_war_tax_bps,
            "alliance_war_tax_total": alliance_war_tax_total,
            "message": "Trade completed, but additional fees were applied due to active war.",
        }
    
    return explain
