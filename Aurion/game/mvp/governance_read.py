from __future__ import annotations

"""Read-only helpers for DAO governance UX.

Keep formatting deterministic and compact so it can be used by:
- Telegram bot (/dao_list)
- Mini app (simple UI)
"""

from typing import Any, Dict, List


def list_active_proposals(world: Dict[str, Any]) -> List[Dict[str, Any]]:
    gov = world.get("governance")
    if not isinstance(gov, dict):
        return []
    active = gov.get("active_proposals")
    if not isinstance(active, list):
        return []
    out: List[Dict[str, Any]] = []
    for p in active:
        if not isinstance(p, dict):
            continue
        out.append(_compact_proposal(p))
    return sorted(out, key=lambda x: str(x.get("proposal_id", "")))


def format_proposal_summary(p: Dict[str, Any]) -> str:
    """Return single-line deterministic summary."""
    pid = str(p.get("proposal_id", ""))
    t = str(p.get("type", ""))
    created_by = str(p.get("created_by", ""))
    votes = p.get("votes") or {}
    yes = sorted(set((votes.get("yes") or []))) if isinstance(votes, dict) else []
    no = sorted(set((votes.get("no") or []))) if isinstance(votes, dict) else []
    payload = p.get("payload") if isinstance(p.get("payload"), dict) else {}
    extra = ""
    if t == "CHANGE_RULESET":
        extra = f" ruleset_id={payload.get('ruleset_id')}"
    elif t == "START_NEW_EPOCH":
        rs = payload.get("ruleset_id")
        extra = f" ruleset_id={rs}" if rs else ""
    return f"{pid} | {t}{extra} | by={created_by} | yes={len(yes)} no={len(no)}"


def _compact_proposal(p: Dict[str, Any]) -> Dict[str, Any]:
    votes = p.get("votes") or {}
    yes = sorted(set((votes.get("yes") or []))) if isinstance(votes, dict) else []
    no = sorted(set((votes.get("no") or []))) if isinstance(votes, dict) else []
    payload = p.get("payload") if isinstance(p.get("payload"), dict) else {}
    return {
        "proposal_id": str(p.get("proposal_id", "")),
        "type": str(p.get("type", "")),
        "created_by": str(p.get("created_by", "")),
        "payload": payload,
        "votes": {"yes": yes, "no": no},
    }
