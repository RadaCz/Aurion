from __future__ import annotations

"""DAO proposal schema (Phase 1).

This is deliberately small and strict.
"""

from typing import Dict

ALLOWED_PROPOSAL_TYPES = {
    "CHANGE_RULESET",   # changes world.epoch_ruleset_id
    "START_NEW_EPOCH",  # increments world.epoch_id (+ optional ruleset)
    "PATCH_RULESET",    # apply ruleset diff (taxes/caps/season params)
    "END_SEASON",       # request season end (DAO)
}

ALLOWED_PATCH_KEYS = {
    "taxes",
    "caps",
    "season_length",
    "region_buffs",
    "reward_params",
    "world_params",
}


def validate_proposal(p: Dict) -> None:
    t = p.get("type")
    if t not in ALLOWED_PROPOSAL_TYPES:
        raise ValueError(f"Invalid proposal type: {t}")
    if "proposal_id" not in p or not p.get("proposal_id"):
        raise ValueError("Missing proposal_id")
    if "created_by" not in p or not p.get("created_by"):
        raise ValueError("Missing created_by")
    if "votes" not in p or not isinstance(p.get("votes"), dict):
        p["votes"] = {"yes": [], "no": []}
    else:
        p["votes"].setdefault("yes", [])
        p["votes"].setdefault("no", [])
    if t == "PATCH_RULESET":
        payload = p.get("payload") if isinstance(p.get("payload"), dict) else {}
        diff = payload.get("diff") if isinstance(payload, dict) else None
        if not isinstance(diff, dict) or not diff:
            raise ValueError("PATCH_RULESET requires payload.diff")
        for k in diff.keys():
            if str(k) not in ALLOWED_PATCH_KEYS:
                raise ValueError(f"PATCH_RULESET unknown diff key: {k}")