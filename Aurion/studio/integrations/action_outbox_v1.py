"""Action outbox V1 (STUDIO_FIRST_WORKING_AUTOMATION).

Append-only, idempotent outbox for outbound automation actions. One action
per (order, run, artifact binding, action type); the action_id is derived
from exactly those, so a duplicate dispatch request always maps to the SAME
action and can never create or send a second one.

Lifecycle (strict):

    QUEUED -> DELIVERING -> DELIVERED
    QUEUED/DELIVERING -> FAILED_RETRYABLE
    FAILED_RETRYABLE -> DELIVERING
    FAILED_RETRYABLE -> FAILED_FINAL   (explicit, bounded by MAX_ATTEMPTS)

Persistence rules (same authority discipline as the run marker store):
- one file per action (`.aurion/status/agent_actions/<action_id>.json`),
  atomic canonical writes under the shared per-workdir lock
- an append-only audit line per transition
  (`.aurion/logs/agent_actions.jsonl`, logical sequence numbers — wall-clock
  is never business truth)
- reads never mutate state
- a malformed action record fails closed (`action_malformed`) and requires
  operator attention; it is never auto-interpreted as QUEUED or DELIVERED
- a DELIVERED action is immutable: restarts and repeated dispatches can
  never deliver it twice
"""

from __future__ import annotations

import hashlib
import os
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps
from studio.monitoring.agent_run_log_v1 import next_run_seq
from studio.persistence.locks_v1 import (
    MalformedAuthorityState,
    append_line,
    read_json,
    read_status,
    workdir_lock,
    write_atomic_text,
)

ACTION_SCHEMA_ID = "agent_action_v1"
ACTION_TYPE_CLIENT_INTAKE_DELIVERY = "client_intake_delivery_v1"

ST_QUEUED = "QUEUED"
ST_DELIVERING = "DELIVERING"
ST_DELIVERED = "DELIVERED"
ST_FAILED_RETRYABLE = "FAILED_RETRYABLE"
ST_FAILED_FINAL = "FAILED_FINAL"
ST_MALFORMED = "MALFORMED"

STATES = (ST_QUEUED, ST_DELIVERING, ST_DELIVERED, ST_FAILED_RETRYABLE, ST_FAILED_FINAL)

MAX_ATTEMPTS = 5

RC_ACTION_MALFORMED = "action_malformed"

_ALLOWED = {
    (ST_QUEUED, ST_DELIVERING),
    (ST_DELIVERING, ST_DELIVERED),
    (ST_QUEUED, ST_FAILED_RETRYABLE),
    (ST_DELIVERING, ST_FAILED_RETRYABLE),
    (ST_FAILED_RETRYABLE, ST_DELIVERING),
    (ST_FAILED_RETRYABLE, ST_FAILED_FINAL),
}


def compute_action_id(*, order_id: str, run_id: str, contract_sha256: str,
                      outputs_manifest_sha256: str, action_type: str) -> str:
    seed = canonical_dumps({
        "order_id": str(order_id),
        "run_id": str(run_id),
        "contract_sha256": str(contract_sha256),
        "outputs_manifest_sha256": str(outputs_manifest_sha256),
        "action_type": str(action_type),
    }).encode("utf-8")
    return hashlib.sha256(seed).hexdigest()[:16]


def _actions_dir(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "status", "agent_actions")


def _action_path(workdir: str, action_id: str) -> str:
    return os.path.join(_actions_dir(workdir), f"{action_id}.json")


def _audit_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "logs", "agent_actions.jsonl")


def read_action(workdir: str, action_id: str) -> Optional[Dict[str, Any]]:
    """Read-only. None when absent; state MALFORMED when unreadable/invalid."""
    res = read_json(workdir, _action_path(workdir, str(action_id or "")))
    if res["status"] == read_status.MISSING:
        return None
    if res["status"] == read_status.MALFORMED:
        return {"action_id": str(action_id), "state": ST_MALFORMED, "attempts": 0}
    obj = res["obj"]
    if obj.get("schema") != ACTION_SCHEMA_ID or obj.get("state") not in STATES:
        return {"action_id": str(action_id), "state": ST_MALFORMED, "attempts": 0}
    return obj


def find_action_for_order(workdir: str, order_id: str) -> Optional[Dict[str, Any]]:
    """Latest-binding action for an order (there is at most one per binding;
    across revisions the newest QUEUED/DELIVERING/DELIVERED wins by seq)."""
    d = _actions_dir(workdir)
    if not os.path.isdir(d):
        return None
    with workdir_lock(workdir):
        best: Optional[Dict[str, Any]] = None
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".json") or fn.endswith(".tmp"):
                continue
            rec = read_action(workdir, fn[:-5])
            if rec is None:
                continue
            if rec.get("state") == ST_MALFORMED:
                return rec  # fail closed: operator attention beats guessing
            if rec.get("order_id") != str(order_id):
                continue
            if best is None or int(rec.get("created_seq") or 0) > int(best.get("created_seq") or 0):
                best = rec
        return best


def _write_action(workdir: str, rec: Dict[str, Any]) -> None:
    write_atomic_text(workdir, _action_path(workdir, rec["action_id"]),
                      canonical_dumps(rec) + "\n")


def _audit(workdir: str, event: Dict[str, Any]) -> None:
    try:
        append_line(workdir, _audit_path(workdir), canonical_dumps(event))
    except OSError:
        return


def create_or_get_action(workdir: str, *, order_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Idempotently create the action for this exact payload binding.

    Returns {"action": rec, "created": bool}. An existing action (any state)
    is returned unchanged — a second creation attempt never resets state or
    re-sends anything.
    """
    action_id = str(payload.get("action_id") or "")
    if not action_id:
        raise MalformedAuthorityState(RC_ACTION_MALFORMED)
    with workdir_lock(workdir):
        existing = read_action(workdir, action_id)
        if existing is not None:
            if existing.get("state") == ST_MALFORMED:
                raise MalformedAuthorityState(RC_ACTION_MALFORMED)
            return {"action": existing, "created": False}
        rec = {
            "schema": ACTION_SCHEMA_ID,
            "action_id": action_id,
            "order_id": str(order_id),
            "state": ST_QUEUED,
            "attempts": 0,
            "last_result_code": "",
            "created_seq": next_run_seq(workdir),
            "payload": payload,
        }
        _write_action(workdir, rec)
        _audit(workdir, {"schema": "agent_action_audit_v1", "action_id": action_id,
                         "from": "", "to": ST_QUEUED, "seq": rec["created_seq"]})
        return {"action": rec, "created": True}


def transition_action(workdir: str, action_id: str, to_state: str, *,
                      result_code: str = "", count_attempt: bool = False,
                      connector_result: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Strict, audited state transition. Returns {ok, action|None, code}.

    - DELIVERED is terminal/immutable (idempotent success on repeat)
    - FAILED_RETRYABLE -> FAILED_FINAL happens explicitly (or automatically
      via attempt bound in mark_attempt_result)
    - malformed records fail closed
    """
    with workdir_lock(workdir):
        rec = read_action(workdir, action_id)
        if rec is None:
            return {"ok": False, "action": None, "code": "action_missing"}
        if rec.get("state") == ST_MALFORMED:
            return {"ok": False, "action": rec, "code": RC_ACTION_MALFORMED}
        cur = str(rec["state"])
        if cur == to_state:
            # Same-state note (e.g. QUEUED + configuration_required): only the
            # result code may change; DELIVERED stays fully immutable.
            if result_code and cur != ST_DELIVERED and str(rec.get("last_result_code")) != result_code:
                rec = dict(rec)
                rec["last_result_code"] = str(result_code)
                _write_action(workdir, rec)
                _audit(workdir, {"schema": "agent_action_audit_v1", "action_id": str(action_id),
                                 "from": cur, "to": cur, "seq": next_run_seq(workdir),
                                 "attempts": rec["attempts"], "code": result_code})
            return {"ok": True, "action": rec, "code": ""}
        if cur == ST_DELIVERED:
            # immutable: never regress, never redeliver
            return {"ok": False, "action": rec, "code": "already_delivered"}
        if (cur, to_state) not in _ALLOWED:
            return {"ok": False, "action": rec, "code": "invalid_transition"}
        rec = dict(rec)
        rec["state"] = to_state
        if count_attempt:
            rec["attempts"] = int(rec.get("attempts") or 0) + 1
        if result_code:
            rec["last_result_code"] = str(result_code)
        elif to_state == ST_DELIVERED:
            rec["last_result_code"] = "delivered"
        if connector_result is not None and to_state == ST_DELIVERED:
            # The connector's business outcome settles exactly once, together
            # with DELIVERED; the record is immutable afterwards.
            rec["connector_result"] = dict(connector_result)
        _write_action(workdir, rec)
        _audit(workdir, {"schema": "agent_action_audit_v1", "action_id": str(action_id),
                         "from": cur, "to": to_state, "seq": next_run_seq(workdir),
                         "attempts": rec["attempts"], "code": rec["last_result_code"]})
        return {"ok": True, "action": rec, "code": ""}


def mark_attempt_result(workdir: str, action_id: str, *, outcome: str,
                        result_code: str,
                        connector_result: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Settle one delivery attempt (the action must be DELIVERING).

    outcome: "delivered" | "retryable" | "permanent".
    Applies the MAX_ATTEMPTS bound: a retryable failure at the bound becomes
    FAILED_FINAL explicitly.
    """
    with workdir_lock(workdir):
        rec = read_action(workdir, action_id)
        if rec is None or rec.get("state") == ST_MALFORMED:
            return {"ok": False, "action": rec, "code": RC_ACTION_MALFORMED}
        if outcome == "delivered":
            return transition_action(workdir, action_id, ST_DELIVERED,
                                     result_code=result_code,
                                     connector_result=connector_result)
        if outcome == "permanent":
            r = transition_action(workdir, action_id, ST_FAILED_RETRYABLE,
                                  result_code=result_code, count_attempt=True)
            if not r.get("ok"):
                return r
            return transition_action(workdir, action_id, ST_FAILED_FINAL, result_code=result_code)
        # retryable
        r = transition_action(workdir, action_id, ST_FAILED_RETRYABLE,
                              result_code=result_code, count_attempt=True)
        if r.get("ok") and int(r["action"].get("attempts") or 0) >= MAX_ATTEMPTS:
            return transition_action(workdir, action_id, ST_FAILED_FINAL,
                                     result_code="attempts_exhausted")
        return r


def connector_result_of(action: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Whitelisted connector business outcome stored on a DELIVERED action."""
    obj = (action or {}).get("connector_result")
    if not isinstance(obj, dict):
        return {}
    return {
        "status": str(obj.get("status") or ""),
        "record_id": str(obj.get("record_id") or ""),
        "draft_id": str(obj.get("draft_id") or ""),
        "draft_mode": str(obj.get("draft_mode") or ""),
        "duplicate": bool(obj.get("duplicate")),
        "reason_code": str(obj.get("reason_code") or ""),
    }


def business_outcome_label(action: Optional[Dict[str, Any]]) -> str:
    """One human sentence for what ACTUALLY happened on the business side.

    Never raw JSON, stack traces, paths or internal codes.
    """
    state = str((action or {}).get("state") or "")
    if state == ST_DELIVERED:
        result = connector_result_of(action)
        if result.get("draft_id") and result.get("draft_mode") == "artifact_pending_gmail_oauth":
            return ("Inquiry stored and email draft created — "
                    "waiting for the Gmail connection to turn it into a real draft.")
        if result.get("draft_id"):
            return "Inquiry stored and email draft created."
        if result.get("record_id") or result.get("status") == "RECORDED":
            return "Inquiry stored."
        return "Delivered to your automation connector."
    if state == ST_FAILED_RETRYABLE:
        return "Delivery failed — it is safe to retry."
    if state in (ST_FAILED_FINAL, ST_MALFORMED):
        return "Needs operator attention."
    return ""


def customer_status(action: Optional[Dict[str, Any]], *, dispatch_ready: bool) -> Dict[str, Any]:
    """Customer-safe projection of the automation status.

    Whitelisted scalars only — no payload dump, no paths, no internals.
    """
    if action is None:
        return {
            "present": False,
            "status": "ready_to_dispatch" if dispatch_ready else "not_ready",
            "label": ("Ready to dispatch." if dispatch_ready
                      else "Complete approval and payment to enable dispatch."),
        }
    state = str(action.get("state") or "")
    code = str(action.get("last_result_code") or "")
    if state == ST_DELIVERED:
        status, label = "delivered", (business_outcome_label(action)
                                      or "Delivered to your automation connector.")
    elif state == ST_MALFORMED or state == ST_FAILED_FINAL:
        status, label = "needs_operator_attention", "Needs operator attention."
    elif state == ST_FAILED_RETRYABLE:
        status, label = "retry_available", "Delivery failed — it is safe to retry."
    elif code == "configuration_required":
        status, label = "configuration_required", (
            "The automation connector is not configured yet — your delivery is safely queued.")
    else:
        status, label = "queued", "Queued for delivery to your automation connector."
    return {
        "present": True,
        "action_id": str(action.get("action_id") or ""),
        "status": status,
        "label": label,
    }
