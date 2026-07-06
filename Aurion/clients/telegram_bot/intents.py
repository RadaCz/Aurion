from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class IntentResult:
    kind: str  # "command" | "status" | "report_list" | "report_show" | "replay_show" | "start" | "dao_list" | "error"
    command: Optional[Dict[str, Any]] = None
    report_id: Optional[str] = None
    battle_id: Optional[str] = None
    message: Optional[str] = None


def intent_to_result(payload: Dict[str, Any]) -> IntentResult:
    if not isinstance(payload, dict):
        return IntentResult(kind="error", message="intent payload must be an object")

    intent = payload.get("intent")
    if not isinstance(intent, str) or not intent.strip():
        return IntentResult(kind="error", message="missing intent")

    intent = intent.strip()

    if intent == "status":
        return IntentResult(kind="status")

    if intent == "start":
        vn = payload.get("village_name")
        if vn is not None and not isinstance(vn, str):
            return IntentResult(kind="error", message="village_name must be string")
        return IntentResult(kind="start", message=vn if isinstance(vn, str) else None)

    if intent == "reports":
        return IntentResult(kind="report_list")

    if intent == "report_show":
        rid = payload.get("report_id")
        if not isinstance(rid, str) or not rid.strip():
            return IntentResult(kind="error", message="missing report_id")
        return IntentResult(kind="report_show", report_id=rid.strip())

    if intent == "build":
        building = payload.get("building")
        if not isinstance(building, str) or not building.strip():
            return IntentResult(kind="error", message="missing building")
        return IntentResult(kind="command", command={"type": "VILLAGE_BUILD_START", "payload": {"building": building.strip()}})

    if intent == "train":
        unit = payload.get("unit")
        count = payload.get("count")
        if not isinstance(unit, str) or not unit.strip():
            return IntentResult(kind="error", message="missing unit")
        if not isinstance(count, int) or count <= 0:
            return IntentResult(kind="error", message="count must be positive int")
        return IntentResult(kind="command", command={"type": "TRAIN", "payload": {"unit": unit.strip(), "count": count}})

    if intent == "quests":
        return IntentResult(kind="quests")

    if intent == "map":
        return IntentResult(kind="map")

    if intent == "claim":
        x = payload.get("x")
        y = payload.get("y")
        if not isinstance(x, int) or not isinstance(y, int):
            return IntentResult(kind="error", message="x and y must be int")
        return IntentResult(kind="command", command={"type": "CLAIM_TILE", "payload": {"x": x, "y": y}})

    if intent == "attack_npc":
        count = payload.get("count", 1)
        if not isinstance(count, int) or count <= 0:
            return IntentResult(kind="error", message="count must be positive int")
        return IntentResult(kind="command", command={"type": "ATTACK", "payload": {"to_village_id": "npc_village_0", "troops": {"militia": count}}})


    if intent == "send":
        from_v = payload.get("from_village_id")
        to_v = payload.get("to_village_id")
        troops = payload.get("troops")
        if not isinstance(from_v, str) or not from_v.strip():
            return IntentResult(kind="error", message="missing from_village_id")
        if not isinstance(to_v, str) or not to_v.strip():
            return IntentResult(kind="error", message="missing to_village_id")
        if not isinstance(troops, dict) or not troops:
            return IntentResult(kind="error", message="missing troops")
        return IntentResult(
            kind="command",
            command={"type": "ATTACK", "payload": {"from_village_id": from_v.strip(), "to_village_id": to_v.strip(), "troops": troops}},
        )

    if intent == "replay_show":
        # Accept either report_id (preferred) or battle_id (will be mapped to battle_<id>.json)
        rid = payload.get("report_id")
        bid = payload.get("battle_id")
        if rid is not None and not isinstance(rid, str):
            return IntentResult(kind="error", message="invalid report_id")
        if bid is not None and not isinstance(bid, str):
            return IntentResult(kind="error", message="invalid battle_id")
        rid_s = (rid or "").strip()
        bid_s = (bid or "").strip()
        if not rid_s and not bid_s:
            return IntentResult(kind="error", message="missing report_id or battle_id")
        return IntentResult(kind="replay_show", report_id=rid_s or None, battle_id=bid_s or None)

    if intent == "dao_list":
        return IntentResult(kind="dao_list")

    if intent == "dao_propose_ruleset":
        rid = payload.get("ruleset_id")
        if not isinstance(rid, str) or not rid.strip():
            return IntentResult(kind="error", message="missing ruleset_id")
        return IntentResult(
            kind="command",
            command={
                "type": "DAO_PROPOSE",
                "payload": {"type": "CHANGE_RULESET", "payload": {"ruleset_id": rid.strip()}},
            },
        )

    if intent == "dao_start_epoch":
        rid = payload.get("ruleset_id")
        if rid is not None and not isinstance(rid, str):
            return IntentResult(kind="error", message="ruleset_id must be string")
        payload_obj: Dict[str, Any] = {}
        rid_s = (rid or "").strip()
        if rid_s:
            payload_obj["ruleset_id"] = rid_s
        return IntentResult(
            kind="command",
            command={
                "type": "DAO_PROPOSE",
                "payload": {"type": "START_NEW_EPOCH", "payload": payload_obj},
            },
        )

    if intent == "dao_vote":
        pid = payload.get("proposal_id")
        v = payload.get("vote")  # yes/no
        if not isinstance(pid, str) or not pid.strip():
            return IntentResult(kind="error", message="missing proposal_id")
        if not isinstance(v, str) or v.strip() not in ("yes", "no"):
            return IntentResult(kind="error", message="vote must be 'yes' or 'no'")
        return IntentResult(
            kind="command",
            command={"type": "DAO_VOTE", "payload": {"proposal_id": pid.strip(), "vote": v.strip()}},
        )

    return IntentResult(kind="error", message=f"unknown intent: {intent}")
