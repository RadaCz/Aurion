"""Operator approval queue V1 (A2).

Read-only, cross-tenant projection of agent orders for the Studio operator,
plus owner resolution for the operator routes. This module creates NO new
store and NO new approval path — it only projects the existing authorities
(orders files, agent phases, approval store, run log) and delegates writes to
the unchanged customer-workdir handlers.

Tenancy rules:
- owner ids come ONLY from the auth user registry (studio.auth.list_user_ids);
  with auth OFF there is exactly one synthetic owner ``local`` = base workdir
- a customer workdir is derived ONLY via resolve_user_workdir — never from a
  URL path segment

Projection rules (whitelist, customer-safe AND operator-safe):
- scalar facts only; no raw intake, drafts, tokens, filesystem paths,
  exception text or unbounded logs
- escalations / open questions appear as counts
- a malformed customer authority store yields a fail-closed item
  (`authority_attention_required`) instead of silently vanishing from the
  queue or rendering a falsely approvable row

Determinism:
- sort: (0 awaiting+ESCALATED, 1 awaiting+PASS, 2 rest) → owner_id → order_id
- logical run sequence only, no wall-clock
- offset/limit pagination (default 50, max 200), stable across repeats
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple

from studio.auth import auth_enabled, list_user_ids, resolve_user_workdir
from studio.persistence.locks_v1 import MalformedAuthorityState

LOCAL_OWNER_ID = "local"

DEFAULT_LIMIT = 50
MAX_LIMIT = 200

# Stable, customer/operator-safe next actions.
NEXT_APPROVE = "approve"
NEXT_REVIEW_ESCALATION = "review_escalation"
NEXT_WAITING_FOR_CUSTOMER = "waiting_for_customer"
NEXT_INVESTIGATE = "investigate"
NEXT_AWAITING_PAYMENT = "awaiting_payment"
NEXT_FINALIZE = "finalize"
NEXT_DELIVERED = "delivered"
NEXT_NONE = "none"


def list_owner_workdirs(base_workdir: str) -> List[Tuple[str, str]]:
    """[(owner_id, workdir)] for every tenant. Registry-driven only."""
    if auth_enabled(base_workdir):
        return [
            (uid, resolve_user_workdir(base_workdir, uid))
            for uid in list_user_ids(base_workdir)
        ]
    return [(LOCAL_OWNER_ID, base_workdir)]


def resolve_owner_workdir(base_workdir: str, owner_id: str) -> Optional[str]:
    """Workdir for a VERIFIED owner id; None when the owner is unknown.

    The filesystem path is never derived from the raw request value — the id
    must first match the registry (or the synthetic local owner), and the
    path itself comes from resolve_user_workdir.
    """
    oid = str(owner_id or "")
    if auth_enabled(base_workdir):
        if oid in set(list_user_ids(base_workdir)):
            return resolve_user_workdir(base_workdir, oid)
        return None
    if oid == LOCAL_OWNER_ID:
        return base_workdir
    return None


def _agent_order_ids(workdir: str) -> List[str]:
    """Agent order ids in one tenant workdir (sorted; non-agent orders are
    filtered out via the existing order-shape check)."""
    from studio.agent_service_api_v1 import _order_is_agent_order

    orders_dir = os.path.join(workdir, "orders")
    if not os.path.isdir(orders_dir):
        return []
    out: List[str] = []
    for fn in sorted(os.listdir(orders_dir)):
        if not fn.lower().endswith(".json"):
            continue
        oid = fn[:-5]
        if _order_is_agent_order(workdir, oid):
            out.append(oid)
    return out


def _attention_item(owner_id: str, order_id: str) -> Dict[str, Any]:
    """Fail-closed row for a tenant whose authority store cannot be trusted."""
    return {
        "owner_id": owner_id,
        "order_id": order_id,
        "agent_id": "client_intake_agent_v1",
        "workflow_phase": "",
        "order_stage": "",
        "verdict": "",
        "risk_level": "",
        "ai_mode": "",
        "approval_required": True,
        "approved": False,
        "paid": False,
        "finalized": False,
        "delivery_blocked_reason": "authority_attention_required",
        "run_id": "",
        "attempt": 0,
        "run_seq": 0,
        "escalation_count": 0,
        "open_question_count": 0,
        "approvable": False,
        "next_action": NEXT_INVESTIGATE,
    }


def _read_ai_mode(workdir: str, order_id: str) -> Tuple[str, bool]:
    """AI mode from the AUTHORITATIVE stored agent contract.

    Returns (safe_enum_value, trusted):
    - contract absent (no run yet)         -> ("unknown", True)
    - valid enum value                     -> (value, True)
    - malformed contract / unknown value   -> ("unknown", False) — the item
      must not stay approvable (operator attention required)
    Never exposes raw contract content."""
    from studio.contracts.agent_contract_v1 import AI_MODES

    p = os.path.join(workdir, "agent", str(order_id), "agent_contract.json")
    if not os.path.isfile(p):
        return "unknown", True
    try:
        with open(p, "r", encoding="utf-8") as f:
            obj = json.load(f)
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        return "unknown", False
    if not isinstance(obj, dict):
        return "unknown", False
    mode = ((obj.get("ai_mode") or {}) if isinstance(obj.get("ai_mode"), dict) else {}).get("mode")
    if mode in AI_MODES:
        return str(mode), True
    return "unknown", False


def _risk_and_questions(workdir: str, order_id: str) -> Tuple[str, int]:
    """Risk level from the persisted risk report + open-question count.

    Read-only; malformed/missing files degrade to empty values (these are
    informational fields, not approval authority)."""
    risk = ""
    questions = 0
    base = os.path.join(workdir, "agent", str(order_id))
    try:
        with open(os.path.join(base, "risk_report.json"), "r", encoding="utf-8") as f:
            obj = json.load(f)
        if isinstance(obj, dict):
            risk = str(obj.get("risk_level") or "")
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        risk = ""
    try:
        with open(os.path.join(base, "outputs", "missing_information.json"), "r", encoding="utf-8") as f:
            obj = json.load(f)
        if isinstance(obj, dict):
            qs = obj.get("questions")
            missing = obj.get("missing_fields")
            questions = len(qs) if isinstance(qs, list) else 0
            if isinstance(missing, list):
                questions = max(questions, len(missing))
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        questions = 0
    return risk, questions


def _next_action(*, verdict: str, approved: bool, paid: bool, finalized: bool, phase: str) -> str:
    if finalized:
        return NEXT_DELIVERED
    if approved:
        if verdict in ("AGENT_RUN_PASS", "AGENT_RUN_ESCALATED"):
            return NEXT_FINALIZE if paid else NEXT_AWAITING_PAYMENT
        return NEXT_INVESTIGATE
    if phase == "AWAITING_HUMAN_APPROVAL":
        if verdict == "AGENT_RUN_ESCALATED":
            return NEXT_REVIEW_ESCALATION
        if verdict == "AGENT_RUN_PASS":
            return NEXT_APPROVE
        return NEXT_INVESTIGATE
    if verdict == "AGENT_RUN_BLOCKED_INPUT":
        return NEXT_WAITING_FOR_CUSTOMER
    if verdict == "AGENT_RUN_FAILED":
        return NEXT_INVESTIGATE
    return NEXT_NONE


def build_queue_item(base_workdir: str, owner_id: str, workdir: str, order_id: str) -> Dict[str, Any]:
    """One projection row. Fail-closed on malformed tenant authority."""
    from studio.agent_service_api_v1 import _entitlement_paid
    from studio.delivery.agent_delivery_bundle_v1 import bundle_out_rel, check_delivery_allowed

    try:
        from studio.agents.order_phases_v1 import get_approval, get_phase
        from studio.monitoring.agent_run_log_v1 import (
            RUN_STATE_MALFORMED,
            latest_run_record,
            read_run_marker,
        )
        from studio.order_lifecycle import get_stage

        phase = get_phase(workdir, order_id)
        approval = get_approval(workdir, order_id)
        latest = latest_run_record(workdir, order_id)
        delivery = check_delivery_allowed(workdir, order_id)
        attempt = 0
        if latest is not None:
            marker = read_run_marker(workdir, str(latest.get("run_id") or ""))
            if marker is not None:
                if marker["state"] == RUN_STATE_MALFORMED:
                    return _attention_item(owner_id, order_id)
                attempt = int(marker.get("attempt") or 0)
    except MalformedAuthorityState:
        return _attention_item(owner_id, order_id)

    paid = _entitlement_paid(workdir, order_id)
    finalized = phase == "DELIVERY_READY" and os.path.isfile(
        os.path.join(workdir, bundle_out_rel(order_id))
    )
    verdict = str((latest or {}).get("verdict") or "")
    approved = bool(approval.get("approved"))
    risk, questions = _risk_and_questions(workdir, order_id)
    ai_mode, ai_trusted = _read_ai_mode(workdir, order_id)
    delivery_ok = bool(delivery.get("ok"))
    blocked = "" if (delivery_ok and paid) else (
        "payment_required" if (delivery_ok and not paid) else str(delivery.get("code") or "")
    )
    approvable = (not approved) and phase == "AWAITING_HUMAN_APPROVAL" and verdict in (
        "AGENT_RUN_PASS", "AGENT_RUN_ESCALATED",
    )
    next_action = _next_action(
        verdict=verdict, approved=approved, paid=paid, finalized=finalized, phase=phase
    )
    if not ai_trusted:
        # A malformed stored contract can never stay approvable — an operator
        # would be approving artifacts whose declared AI mode cannot be read.
        approvable = False
        blocked = "authority_attention_required"
        next_action = NEXT_INVESTIGATE
    return {
        "owner_id": str(owner_id),
        "order_id": str(order_id),
        "agent_id": str((latest or {}).get("agent_id") or "client_intake_agent_v1"),
        "workflow_phase": phase or "INTAKE_RECEIVED",
        "order_stage": get_stage(workdir=workdir, order_id=order_id) or "CREATED",
        "verdict": verdict,
        "risk_level": risk,
        "ai_mode": ai_mode,
        "approval_required": True,
        "approved": approved,
        "paid": paid,
        "finalized": finalized,
        "delivery_blocked_reason": blocked,
        "run_id": str((latest or {}).get("run_id") or ""),
        "attempt": attempt,
        "run_seq": int((latest or {}).get("finished_at") or 0),
        "escalation_count": len((latest or {}).get("escalations") or []),
        "open_question_count": questions,
        "approvable": approvable,
        "next_action": next_action,
    }


def _sort_key(item: Dict[str, Any]) -> Tuple[int, str, str]:
    awaiting = item.get("workflow_phase") == "AWAITING_HUMAN_APPROVAL" and not item.get("approved")
    if awaiting and item.get("verdict") == "AGENT_RUN_ESCALATED":
        rank = 0
    elif awaiting and item.get("verdict") == "AGENT_RUN_PASS":
        rank = 1
    else:
        rank = 2
    return (rank, str(item.get("owner_id")), str(item.get("order_id")))


def clamp_paging(limit: Any, offset: Any) -> Tuple[int, int]:
    try:
        lim = int(limit)
    except (TypeError, ValueError):
        lim = DEFAULT_LIMIT
    try:
        off = int(offset)
    except (TypeError, ValueError):
        off = 0
    lim = max(1, min(MAX_LIMIT, lim if lim > 0 else DEFAULT_LIMIT))
    off = max(0, off)
    return lim, off


def build_approval_queue(base_workdir: str, *, limit: Any = None, offset: Any = None) -> Dict[str, Any]:
    """Deterministic, read-only queue projection across all tenants.

    Tenant failures never disappear silently: an unreadable registry or a
    tenant whose orders cannot be enumerated surfaces as `partial: true` plus
    a `tenant_attention` entry (owner + stable code only — no paths, no
    exception text) and raises the blocked count. The queue never pretends to
    be complete when it is not."""
    lim, off = clamp_paging(limit, offset)
    items: List[Dict[str, Any]] = []
    tenant_attention: List[Dict[str, str]] = []

    try:
        owners = list_owner_workdirs(base_workdir)
    except (OSError, UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
        owners = []
        tenant_attention.append({"owner_id": "", "code": "registry_unreadable"})

    for owner_id, workdir in owners:
        try:
            order_ids = _agent_order_ids(workdir)
        except OSError:
            tenant_attention.append({"owner_id": str(owner_id), "code": "tenant_unreadable"})
            continue
        for oid in order_ids:
            items.append(build_queue_item(base_workdir, owner_id, workdir, oid))
    items.sort(key=_sort_key)

    counts = {"pending": 0, "escalated": 0, "approved": 0, "blocked": 0}
    for it in items:
        awaiting = it["workflow_phase"] == "AWAITING_HUMAN_APPROVAL" and not it["approved"]
        if awaiting and it["verdict"] == "AGENT_RUN_ESCALATED":
            counts["escalated"] += 1
            counts["pending"] += 1
        elif awaiting:
            counts["pending"] += 1
        elif it["approved"]:
            counts["approved"] += 1
        else:
            counts["blocked"] += 1
    counts["blocked"] += len(tenant_attention)

    return {
        "status": "ok",
        "schema": "agent_operator_queue_v1",
        "total": len(items),
        "offset": off,
        "limit": lim,
        "counts": counts,
        "partial": bool(tenant_attention),
        "tenant_attention_count": len(tenant_attention),
        "tenant_attention": tenant_attention,
        "items": items[off:off + lim],
    }
