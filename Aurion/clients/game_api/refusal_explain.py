"""Refusal explanation registry.

Provides human-readable explanations for machine-readable refusal reason codes.
"""

from __future__ import annotations


# Registry of refusal reason codes to human-readable explanations
REFUSAL_EXPLAIN: dict[str, str] = {
    # Common validation errors
    "missing_player_id": "Player ID is required",
    "missing_key": "Key parameter is required",
    "missing_command_id": "Command ID is required",
    "unknown_key": "Unknown key parameter",
    "invalid_tactic": "Invalid defense tactic specified",
    "invalid_coords": "Invalid coordinates provided",
    "invalid_json": "Invalid JSON format",
    
    # Authorization errors
    "unauthorized": "Action not authorized",
    "bad_origin": "Request origin not allowed",
    
    # Resource errors
    "no_village_at_coords": "No enemy village on that tile — scout the map for a target to raid.",
    "write_failed": "Failed to write command",
    
    # Rate limiting
    "rate_limited": "Too many requests, please try again later",
    
    # State errors
    "season_not_ended": "Season has not ended yet",
    "season_end_state_failed": "Failed to process season end state",
    "season_scores_failed": "Failed to calculate season scores",
    "season_archive_list_failed": "Failed to list season archives",
    "season_claim_failed": "Failed to claim season rewards",
    "invalid_report_json": "Invalid report JSON format",
    
    # Command errors
    "events_scan_failed": "Failed to scan events",
}


def explain_refusal(reason_code: str) -> str:
    """Get human-readable explanation for a refusal reason code.
    
    Args:
        reason_code: Machine-readable reason code
        
    Returns:
        Human-readable explanation, or fallback message if code unknown
    """
    return REFUSAL_EXPLAIN.get(reason_code, f"Action rejected: {reason_code}")
