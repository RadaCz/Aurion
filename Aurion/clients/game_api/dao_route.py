"""GET /api/dao/proposals — extracted from service.py."""

from __future__ import annotations

from typing import Any


def handle_dao_get(handler: Any, path: str) -> bool:
    if path != "/api/dao/proposals":
        return False
    from game.mvp.governance_read import format_proposal_summary, list_active_proposals

    world = handler._load_world()
    proposals = list_active_proposals(world)
    compact = [
        {
            "proposal_id": p.get("proposal_id"),
            "type": p.get("type"),
            "created_by": p.get("created_by"),
            "summary": format_proposal_summary(p),
            "votes": p.get("votes", {"yes": [], "no": []}),
        }
        for p in proposals
    ]
    handler._send_json(200, {"active_proposals": compact})
    return True
