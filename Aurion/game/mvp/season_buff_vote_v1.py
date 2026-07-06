"""Season buff vote v1 — one visible DAO drama loop (read-only + seed helper)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from game.mvp.dao_schema import validate_proposal
from game.mvp.governance_read import list_active_proposals

_SCHEMA = "season_buff_vote_v1"
_MARKER = "season_buff_vote_v1"


def build_initial_season_buff_proposal(*, seed: int = 1) -> Dict[str, Any]:
    """Deterministic default proposal seeded at world init (system council)."""
    rate = 5 + (int(seed) % 2)  # 5 or 6 — visible but safe
    p = {
        "proposal_id": "P1-SEASON-BUFF",
        "type": "PATCH_RULESET",
        "created_by": "season_council",
        "created_tick": 0,
        "payload": {
            "diff": {
                "world_params": {"resource_rate_per_tick": int(rate)},
            }
        },
        "votes": {"yes": [], "no": []},
    }
    validate_proposal(p)
    return p


def is_season_buff_proposal(p: Dict[str, Any]) -> bool:
    if str(p.get("type") or "") != "PATCH_RULESET":
        return False
    pid = str(p.get("proposal_id") or "")
    if pid.startswith("P1-SEASON-BUFF") or "SEASON-BUFF" in pid:
        return True
    payload = p.get("payload") if isinstance(p.get("payload"), dict) else {}
    diff = payload.get("diff") if isinstance(payload.get("diff"), dict) else {}
    wp = diff.get("world_params") if isinstance(diff.get("world_params"), dict) else {}
    return "resource_rate_per_tick" in wp or "loot_percent" in wp


def _describe_buff(p: Dict[str, Any]) -> str:
    payload = p.get("payload") if isinstance(p.get("payload"), dict) else {}
    diff = payload.get("diff") if isinstance(payload.get("diff"), dict) else {}
    wp = diff.get("world_params") if isinstance(diff.get("world_params"), dict) else {}
    if "resource_rate_per_tick" in wp:
        return f"+{int(wp.get('resource_rate_per_tick') or 0)} surovin/tick pro celou mapu (příští sezóna)"
    if "loot_percent" in wp:
        return f"Kořist z raidů → {float(wp.get('loot_percent') or 0):.0%}"
    return "Změna pravidel příští sezóny"


def build_season_buff_vote_surface(
    world: Optional[Dict[str, Any]],
    *,
    player_id: str,
    act: int = 1,
) -> Dict[str, Any]:
    """Featured season-buff vote card for governance UI."""
    pid = str(player_id or "").strip()
    if int(act) < 2:
        return {"schema": _SCHEMA, "visible": False, "featured": None}

    proposals = list_active_proposals(world if isinstance(world, dict) else {})
    featured: Optional[Dict[str, Any]] = None
    for p in proposals:
        if is_season_buff_proposal(p):
            featured = p
            break

    if featured is None:
        return {
            "schema": _SCHEMA,
            "visible": False,
            "featured": None,
            "headline": "Sezónní hlasování se připravuje",
            "detail": "Po prvních raidech se objeví návrh buffu pro další sezónu.",
        }

    votes = featured.get("votes") if isinstance(featured.get("votes"), dict) else {}
    yes = sorted(set(votes.get("yes") or []))
    no = sorted(set(votes.get("no") or []))
    my_vote = None
    if pid in yes:
        my_vote = "yes"
    elif pid in no:
        my_vote = "no"

    prop_id = str(featured.get("proposal_id") or "")
    buff_text = _describe_buff(featured)
    total = len(yes) + len(no)

    return {
        "schema": _SCHEMA,
        "visible": True,
        "featured": {
            "proposal_id": prop_id,
            "title": "Hlasuj: buff příští sezóny",
            "buff_summary": buff_text,
            "campaign_line": "Tvůj hlas určí tempo ekonomiky v Act III a dál.",
            "votes_yes": len(yes),
            "votes_no": len(no),
            "votes_total": total,
            "my_vote": my_vote,
            "can_vote": my_vote is None and bool(pid),
            "vote_api": "/api/dao/vote",
        },
        "headline": "🗳️ Sezónní rada",
        "detail": buff_text,
    }
