"""HTTP handlers for the agent service vertical slice (AGENT_SERVICE_MVP).

Kept in a separate module so studio/http_api.py only carries a thin dispatch
hook. All responses are customer-safe: stable codes and labels only, never
exception text or internal reason codes.

Routes (relative to the Studio API root):
  GET  /agent/orders/<order_id>/status     customer projection (read-only)
  GET  /agent/orders/<order_id>/bundle     download the finalized bundle
                                           (PURE READ — builds nothing,
                                           mutates nothing; A1.1)
  POST /agent/orders/<order_id>/run        execute the intake agent (idempotent)
  POST /agent/orders/<order_id>/approve    record human approval (operator)
  POST /agent/orders/<order_id>/finalize   build + verify the delivery bundle
                                           and atomically reach DELIVERY_READY
  POST /agent/orders/<order_id>/downloaded explicit audit ack that the customer
                                           received the bundle (marks the
                                           commercial DOWNLOADED stage)
  POST /agent/orders/<order_id>/revise     start a new revision after
                                           approval/delivery (voids approval)

Authorization model (existing Studio patterns):
  - auth enabled  => bearer token required upstream; per-user workdir isolation
  - ownership     => the order must exist in the caller's workdir, else 403
    (existence of foreign orders is never revealed)
  - approve       => requires admin role when auth is enabled
  - finalize      => run + exactly-matching human approval + payment entitlement

Trade-off (documented): the commercial DOWNLOADED lifecycle stage used to be
written by the GET download itself. A1.1 makes GET a strict read (10x GET must
be byte-identical and leave the workdir untouched), so DOWNLOADED is now an
explicit client acknowledgement via POST .../downloaded — best-effort client
truth instead of server-observed read, in exchange for the read-only GET
invariant.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple

from studio.agents.client_intake_agent_v1 import run_client_intake_agent
from studio.agents.order_phases_v1 import (
    get_approval,
    get_phase,
    get_revision,
    record_human_approval,
    start_revision,
)
from studio.delivery.agent_delivery_bundle_v1 import (
    build_agent_delivery_bundle,
    bundle_out_rel,
    check_delivery_allowed,
    verify_agent_delivery_bundle,
)
from studio.discovery.workflow_discovery_v1 import REQUIRED_INTAKE_FIELDS
from studio.monitoring.agent_run_log_v1 import (
    customer_projection,
    latest_run_record,
    next_run_seq,
    read_run_records,
)
from studio.order_lifecycle import get_stage, mark_stage

AGENT_TEMPLATE_ID = "client_intake_agent"

# (status_code, json_obj) or (status_code, raw_bytes, content_type, extra_headers)
JsonResult = Tuple[int, Dict[str, Any]]

_CUSTOMER_FACTS = {
    "title": "Client Intake Agent",
    "risk_level": "MEDIUM",
    "mode": "human_review_required",
    "ai_mode": "deterministic_local",
    "does": [
        "Drafts a project scope from your structured intake.",
        "Lists missing information as concrete follow-up questions.",
        "Prepares a project checklist.",
        "Prepares a client reply draft for you to review and send yourself.",
    ],
    "does_not": [
        "Never sends email or messages automatically.",
        "Never makes legal or financial decisions.",
        "Never invents missing data.",
        "Never changes data in external systems.",
    ],
    "escalation_policy": [
        "Missing input stops the run and produces questions.",
        "Ambiguous scope is flagged for clarification.",
        "Policy-blocked requests require an operator decision.",
        "Every delivery requires recorded human approval.",
    ],
    "required_inputs": list(REQUIRED_INTAKE_FIELDS),
}


def _order_exists(workdir: str, order_id: str) -> bool:
    if not order_id or "/" in order_id or "\\" in order_id or ".." in order_id:
        return False
    return os.path.isfile(os.path.join(workdir, "orders", f"{order_id}.json"))


def _order_is_agent_order(workdir: str, order_id: str) -> bool:
    p = os.path.join(workdir, "orders", f"{order_id}.json")
    try:
        obj = json.loads(open(p, "r", encoding="utf-8-sig").read())
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        return False
    if not isinstance(obj, dict):
        return False
    od = obj.get("order_data")
    if not isinstance(od, dict):
        return False
    spec = od.get("full_spec")
    return isinstance(spec, dict) and spec.get("template_id") == AGENT_TEMPLATE_ID


def _entitlement_paid(workdir: str, order_id: str) -> bool:
    p = os.path.join(workdir, ".aurion", "status", "studio_entitlements.json")
    try:
        if not os.path.isfile(p):
            return False
        obj = json.loads(open(p, "r", encoding="utf-8").read())
        rec = obj.get(str(order_id)) if isinstance(obj, dict) else None
        return isinstance(rec, dict) and rec.get("paid") is True
    except (OSError, UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
        return False


def _monitoring_summary(workdir: str, order_id: str) -> Dict[str, Any]:
    counts: Dict[str, int] = {}
    for rec in read_run_records(workdir, order_id=order_id):
        v = str(rec.get("verdict") or "")
        counts[v] = counts.get(v, 0) + 1
    return {"runs_total": sum(counts.values()), "verdict_counts": counts}


def _forbidden() -> JsonResult:
    return 403, {"status": "error", "code": "forbidden"}


def agent_order_status(workdir: str, order_id: str) -> JsonResult:
    """Customer projection for one agent order."""
    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _forbidden()

    approval = get_approval(workdir, order_id)
    latest = latest_run_record(workdir, order_id)
    delivery = check_delivery_allowed(workdir, order_id)
    paid = _entitlement_paid(workdir, order_id)
    delivery_ready = bool(delivery.get("ok")) and paid

    phase = get_phase(workdir, order_id) or "INTAKE_RECEIVED"
    zip_path = os.path.join(workdir, bundle_out_rel(order_id))
    finalized = phase == "DELIVERY_READY" and os.path.isfile(zip_path)
    return 200, {
        "status": "ok",
        "schema": "agent_order_status_v1",
        "order_id": str(order_id),
        "agent": dict(_CUSTOMER_FACTS),
        "order_stage": get_stage(workdir=workdir, order_id=order_id) or "CREATED",
        "workflow_phase": phase,
        "revision": get_revision(workdir, order_id),
        "approval": {
            "required": True,
            "approved": bool(approval.get("approved")),
        },
        "paid": paid,
        "last_run": customer_projection(latest),
        "monitoring": _monitoring_summary(workdir, order_id),
        "delivery_ready": delivery_ready,
        "finalized": finalized,
        "delivery_blocked_reason": (
            "" if delivery_ready else (
                "payment_required" if (delivery.get("ok") and not paid) else str(delivery.get("code") or "")
            )
        ),
        "setup_steps": [
            "Submit the structured intake (all required fields).",
            "Run the agent and review the drafts.",
            "Resolve escalations (answer open questions) if any.",
            "Wait for operator approval.",
            "Pay (if not already) and download the verified bundle.",
        ],
    }


def agent_order_run(workdir: str, order_id: str, body: Any) -> JsonResult:
    """Execute the intake agent for an owned order. Idempotent per payload."""
    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _forbidden()
    if not isinstance(body, dict):
        return 400, {"status": "error", "code": "invalid_body"}

    intake = body.get("intake")
    requested_mode = str(body.get("requested_mode") or "human_review_required")
    result = run_client_intake_agent(
        workdir, order_id, intake, requested_mode=requested_mode
    )

    # A1.1 authority outcomes (customer-safe stable codes).
    if str(result.get("status") or "") == "in_progress":
        return 409, {"status": "error", "code": "run_in_progress",
                     "order_id": str(order_id), "run_id": str(result.get("run_id") or "")}
    if str(result.get("status") or "") == "rejected":
        return 409, {"status": "error", "code": str((result.get("reason_codes") or ["rejected"])[0]),
                     "order_id": str(order_id)}

    # Customer-safe response: verdict + labels + outputs, no internal codes.
    latest = latest_run_record(workdir, order_id)
    proj = customer_projection(latest if latest and latest.get("run_id") == result.get("run_id") else None)
    questions: List[str] = []
    mi_path = os.path.join(workdir, "agent", str(order_id), "outputs", "missing_information.json")
    if os.path.isfile(mi_path):
        try:
            mi = json.loads(open(mi_path, "r", encoding="utf-8").read())
            if isinstance(mi, dict):
                questions = [str(q) for q in (mi.get("questions") or [])]
        except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
            questions = []
    return 200, {
        "status": "ok",
        "schema": "agent_run_response_v1",
        "order_id": str(order_id),
        "run_id": str(result.get("run_id") or ""),
        "verdict": str(result.get("verdict") or ""),
        "duplicate": bool(result.get("duplicate")),
        "approval_state": str(result.get("approval_state") or "human_approval_required"),
        "open_questions": questions,
        "run": proj,
    }


def reviewed_approval(
    workdir: str,
    order_id: str,
    *,
    base_workdir: str,
    owner_id: str,
    auth_on: bool,
    is_admin: bool,
    approver: str,
    body: Any,
) -> JsonResult:
    """SINGLE source of truth for human approval (A2.2.1).

    Every approval path — the operator route AND the legacy per-order route —
    goes through here; there is no way to record a human approval without a
    fully server-enforced review. Under ONE workdir_lock this:

      1. rebuilds the current review packet (consistent snapshot),
      2. requires review_ack in the body,
      3. requires the expected binding in the body,
      4. requires packet.approvable AND empty attention_codes,
      5. requires the expected binding to equal THIS packet's binding,
      6. only then delegates to record_human_approval.

    Reject codes are stable and leave the approval store, phase/status store,
    phase audit, run log and review documents byte-identical:
      review_ack_required / review_binding_required /
      review_not_approvable / review_stale.

    A new run cannot slip artifacts in between the check and the write: it
    would have to pass begin_run(), which takes this same lock.
    """
    from studio.operator.review_packet_v1 import build_review_packet
    from studio.persistence.locks_v1 import workdir_lock

    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _forbidden()
    if auth_on and not is_admin:
        return _forbidden()

    payload = body if isinstance(body, dict) else {}
    if payload.get("review_ack") is not True:
        return 409, {"status": "error", "code": "review_ack_required"}
    expected = {
        "run_id": str(payload.get("expected_run_id") or ""),
        "contract_sha256": str(payload.get("expected_contract_sha256") or ""),
        "outputs_manifest_sha256": str(payload.get("expected_outputs_manifest_sha256") or ""),
    }
    if not all(expected.values()):
        return 409, {"status": "error", "code": "review_binding_required"}

    with workdir_lock(workdir):
        packet = build_review_packet(base_workdir, owner_id, workdir, order_id)
        # 1) The reviewed artifacts must still be exactly what is on disk.
        if any(expected[k] != str(packet.get(k) or "") for k in expected):
            return 409, {"status": "error", "code": "review_stale"}
        # 2) Re-confirming an already-approved order (same binding) is the
        #    idempotent path — the packet is no longer "approvable", but the
        #    operator reviewed exactly the approved artifacts, so delegate.
        already_approved = get_approval(workdir, order_id).get("approved") is True
        if not already_approved and (not packet.get("approvable") or packet.get("attention_codes")):
            return 409, {"status": "error", "code": "review_not_approvable"}

        res = record_human_approval(
            workdir, order_id,
            approved_by=approver or "local_operator",
            approval_seq=next_run_seq(workdir),
        )
        if not res.get("ok"):
            return 409, {"status": "error", "code": str(res.get("code") or "invalid_transition")}
        return 200, {
            "status": "ok",
            "schema": "agent_approval_response_v1",
            "order_id": str(order_id),
            "approved": True,
            "duplicate": bool(res.get("duplicate")),
        }


def agent_order_finalize(workdir: str, order_id: str) -> JsonResult:
    """Explicit build path (A1.1): verify gates, build + verify the bundle,
    atomically reach DELIVERY_READY. Idempotent — an already finalized order
    whose bundle still verifies returns the same metadata without rebuilding.
    """
    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _forbidden()

    gate = check_delivery_allowed(workdir, order_id)
    if not gate.get("ok"):
        return 409, {"status": "error", "code": str(gate.get("code") or "not_deliverable")}
    if not _entitlement_paid(workdir, order_id):
        return 402, {"status": "error", "code": "payment_required"}

    import hashlib as _hashlib

    existing = os.path.join(workdir, bundle_out_rel(order_id))
    duplicate = False
    if (
        get_phase(workdir, order_id) == "DELIVERY_READY"
        and os.path.isfile(existing)
        and verify_agent_delivery_bundle(existing).get("ok")
    ):
        duplicate = True
        bundle_sha = _hashlib.sha256(open(existing, "rb").read()).hexdigest()
        zip_rel = bundle_out_rel(order_id)
    else:
        built = build_agent_delivery_bundle(workdir, order_id)
        if not built.get("ok"):
            return 409, {"status": "error", "code": str(built.get("code") or "bundle_failed")}
        verify = verify_agent_delivery_bundle(built["zip_path"])
        if not verify.get("ok"):
            return 409, {"status": "error", "code": "verify_failed"}
        bundle_sha = str(built.get("bundle_sha256") or "")
        zip_rel = str(built.get("zip_rel") or "")

    # Commercial lifecycle: the deliverable exists and passed verification.
    mark_stage(workdir=workdir, order_id=str(order_id), stage="BUILT")
    mark_stage(workdir=workdir, order_id=str(order_id), stage="VERIFIED")
    return 200, {
        "status": "ok",
        "schema": "agent_finalize_response_v1",
        "order_id": str(order_id),
        "zip_rel": zip_rel,
        "bundle_sha256": bundle_sha,
        "duplicate": duplicate,
    }


def agent_order_bundle(workdir: str, order_id: str) -> Tuple[int, bytes, str, Optional[Dict[str, str]]]:
    """Serve the finalized bundle bytes. PURE READ (A1.1):
    builds nothing, mutates no phase and no commercial lifecycle; repeated
    reads are byte-identical and leave the workdir untouched.
    """
    def _json(code: int, obj: Dict[str, Any]) -> Tuple[int, bytes, str, Optional[Dict[str, str]]]:
        return code, json.dumps(obj, indent=2, sort_keys=True).encode("utf-8"), "application/json; charset=utf-8", None

    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _json(403, {"status": "error", "code": "forbidden"})

    if get_phase(workdir, order_id) != "DELIVERY_READY":
        return _json(409, {"status": "error", "code": "not_finalized"})
    zip_path = os.path.join(workdir, bundle_out_rel(order_id))
    if not os.path.isfile(zip_path):
        return _json(409, {"status": "error", "code": "not_finalized"})
    # Read-only re-verification: a corrupted artifact fails closed.
    if not verify_agent_delivery_bundle(zip_path).get("ok"):
        return _json(403, {"status": "error", "code": "verify_failed"})
    try:
        data = open(zip_path, "rb").read()
    except OSError:
        return _json(409, {"status": "error", "code": "bundle_failed"})
    fname = os.path.basename(bundle_out_rel(order_id))
    import hashlib as _hashlib

    return 200, data, "application/zip", {
        "Content-Disposition": f'attachment; filename="{fname}"',
        "X-Bundle-Sha256": _hashlib.sha256(data).hexdigest(),
    }


def agent_order_downloaded(workdir: str, order_id: str) -> JsonResult:
    """Explicit audit acknowledgement that the customer received the bundle.

    Records the commercial DOWNLOADED stage without touching the ZIP (see the
    module-docstring trade-off). Idempotent (monotonic lifecycle)."""
    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _forbidden()
    if get_phase(workdir, order_id) != "DELIVERY_READY":
        return 409, {"status": "error", "code": "not_finalized"}
    zip_path = os.path.join(workdir, bundle_out_rel(order_id))
    if not os.path.isfile(zip_path):
        return 409, {"status": "error", "code": "not_finalized"}
    mark_stage(workdir=workdir, order_id=str(order_id), stage="DOWNLOADED")
    return 200, {"status": "ok", "schema": "agent_downloaded_response_v1", "order_id": str(order_id)}


def agent_order_revise(workdir: str, order_id: str) -> JsonResult:
    """Start a new revision (A1.1): voids the stored approval, keeps audit
    history, returns the workflow to INTAKE_RECEIVED with revision+1."""
    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _forbidden()
    res = start_revision(workdir, order_id)
    if not res.get("ok"):
        return 409, {"status": "error", "code": str(res.get("code") or "invalid_transition")}
    return 200, {
        "status": "ok",
        "schema": "agent_revision_response_v1",
        "order_id": str(order_id),
        "revision": int(res.get("revision") or 0),
    }


# ---------------------------------------------------------------------------
# Automation dispatch (STUDIO_FIRST_WORKING_AUTOMATION): one idempotent
# outbound action per approved+paid+verified order, delivered to the
# configured webhook connector. Operates on the caller's own workdir.
# ---------------------------------------------------------------------------

def _action_dispatch_ready(workdir: str, order_id: str) -> bool:
    from studio.automation.client_intake_action_v1 import check_dispatch_allowed

    return bool(check_dispatch_allowed(
        workdir, order_id, entitlement_paid=_entitlement_paid(workdir, order_id)).get("ok"))


def agent_order_dispatch(workdir: str, order_id: str) -> JsonResult:
    """Queue the single delivery action (idempotent) and attempt delivery.

    A dispatch before all authority gates pass is rejected and creates NO
    outbox action. A duplicate dispatch returns the SAME action and never
    sends a second one.
    """
    from studio.automation.client_intake_action_v1 import build_action_payload, check_dispatch_allowed
    from studio.integrations.action_outbox_v1 import create_or_get_action, customer_status
    from studio.integrations.webhook_delivery_v1 import attempt_delivery
    from studio.persistence.locks_v1 import MalformedAuthorityState

    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _forbidden()

    gate = check_dispatch_allowed(workdir, order_id, entitlement_paid=_entitlement_paid(workdir, order_id))
    if not gate.get("ok"):
        return 409, {"status": "error", "code": str(gate.get("code") or "not_ready")}

    payload, code = build_action_payload(workdir, order_id)
    if payload is None:
        return 409, {"status": "error", "code": code or "not_ready"}
    try:
        created = create_or_get_action(workdir, order_id=order_id, payload=payload)
    except MalformedAuthorityState:
        return 409, {"status": "error", "code": "action_malformed"}
    action = created["action"]
    # Attempt delivery now (idempotent; unconfigured connector stays queued).
    if action.get("state") in ("QUEUED", "FAILED_RETRYABLE"):
        res = attempt_delivery(workdir, order_id_action_id(action))
        action = res.get("action") or action

    proj = customer_status(action, dispatch_ready=True)
    return 200, {
        "status": "ok",
        "schema": "agent_dispatch_response_v1",
        "order_id": str(order_id),
        "duplicate": not created["created"],
        "action": proj,
    }


def order_id_action_id(action: Dict[str, Any]) -> str:
    return str(action.get("action_id") or "")


def agent_order_action_status(workdir: str, order_id: str) -> JsonResult:
    """PURE READ: current automation status for an order. Never mutates."""
    from studio.integrations.action_outbox_v1 import customer_status, find_action_for_order
    from studio.persistence.locks_v1 import MalformedAuthorityState

    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _forbidden()
    try:
        action = find_action_for_order(workdir, order_id)
    except MalformedAuthorityState:
        return 200, {"status": "ok", "schema": "agent_action_status_v1", "order_id": str(order_id),
                     "action": {"present": True, "status": "needs_operator_attention",
                                "label": "Needs operator attention."}}
    ready = _action_dispatch_ready(workdir, order_id)
    return 200, {
        "status": "ok",
        "schema": "agent_action_status_v1",
        "order_id": str(order_id),
        "action": customer_status(action, dispatch_ready=ready),
    }


def operator_order_retry_action(base_workdir: str, owner_id: str, order_id: str) -> JsonResult:
    """Operator retry for a retryable failed action (admin-only upstream)."""
    from studio.integrations.action_outbox_v1 import (
        ST_FAILED_RETRYABLE,
        find_action_for_order,
    )
    from studio.integrations.webhook_delivery_v1 import attempt_delivery
    from studio.operator.approval_queue_v1 import resolve_owner_workdir
    from studio.persistence.locks_v1 import MalformedAuthorityState

    workdir = resolve_owner_workdir(base_workdir, owner_id)
    if workdir is None:
        return _forbidden()
    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _forbidden()
    try:
        action = find_action_for_order(workdir, order_id)
    except MalformedAuthorityState:
        return 409, {"status": "error", "code": "action_malformed"}
    if action is None:
        return 409, {"status": "error", "code": "no_action"}
    if str(action.get("state")) != ST_FAILED_RETRYABLE:
        return 409, {"status": "error", "code": "not_retryable"}
    res = attempt_delivery(workdir, str(action.get("action_id") or ""))
    return 200, {
        "status": "ok",
        "schema": "agent_action_retry_response_v1",
        "order_id": str(order_id),
        "state": str((res.get("action") or {}).get("state") or ""),
        "last_result_code": str((res.get("action") or {}).get("last_result_code") or ""),
    }


def operator_order_action_detail(base_workdir: str, owner_id: str, order_id: str) -> JsonResult:
    """Operator-safe action detail: id, state, attempts, safe last result."""
    from studio.integrations.action_outbox_v1 import (
        business_outcome_label,
        connector_result_of,
        find_action_for_order,
    )
    from studio.operator.approval_queue_v1 import resolve_owner_workdir
    from studio.persistence.locks_v1 import MalformedAuthorityState

    workdir = resolve_owner_workdir(base_workdir, owner_id)
    if workdir is None:
        return _forbidden()
    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _forbidden()
    try:
        action = find_action_for_order(workdir, order_id)
    except MalformedAuthorityState:
        action = {"action_id": "", "state": "MALFORMED", "attempts": 0, "last_result_code": ""}
    if action is None:
        return 200, {"status": "ok", "schema": "agent_action_detail_v1",
                     "order_id": str(order_id), "present": False}
    return 200, {
        "status": "ok",
        "schema": "agent_action_detail_v1",
        "order_id": str(order_id),
        "present": True,
        "action_id": str(action.get("action_id") or ""),
        "state": str(action.get("state") or ""),
        "attempts": int(action.get("attempts") or 0),
        "last_result_code": str(action.get("last_result_code") or ""),
        "retryable": str(action.get("state")) == "FAILED_RETRYABLE",
        "business_outcome": business_outcome_label(action),
        "connector_result": connector_result_of(action),
    }


# ---------------------------------------------------------------------------
# Operator routes (A2): admin-only, cross-tenant projection + delegated
# approval. They receive the BASE workdir (never the admin's per-user one)
# and resolve customer workdirs exclusively through the verified registry
# (studio/operator/approval_queue_v1.resolve_owner_workdir).
# ---------------------------------------------------------------------------

def _operator_authorized(*, auth_on: bool, is_admin: bool) -> bool:
    return is_admin if auth_on else True


def operator_queue(base_workdir: str, *, limit: Any = None, offset: Any = None) -> JsonResult:
    from studio.operator.approval_queue_v1 import build_approval_queue

    return 200, build_approval_queue(base_workdir, limit=limit, offset=offset)


def operator_order_status(base_workdir: str, owner_id: str, order_id: str) -> JsonResult:
    """Operator detail = the customer-safe status projection + operator facts
    (owner, artifact binding hashes, approval binding). No drafts, no intake."""
    from studio.agents.artifact_binding_v1 import compute_artifact_binding
    from studio.operator.approval_queue_v1 import (
        build_queue_item,
        resolve_owner_workdir,
    )

    workdir = resolve_owner_workdir(base_workdir, owner_id)
    if workdir is None:
        return _forbidden()
    code, obj = agent_order_status(workdir, order_id)
    if code != 200:
        return code, obj
    approval = get_approval(workdir, order_id)
    obj["schema"] = "agent_operator_order_status_v1"
    obj["owner_id"] = str(owner_id)
    obj["queue_item"] = build_queue_item(base_workdir, str(owner_id), workdir, order_id)
    obj["binding"] = {
        "current": compute_artifact_binding(workdir, order_id),
        "approval": {
            "run_id": str(approval.get("run_id") or ""),
            "contract_sha256": str(approval.get("contract_sha256") or ""),
            "outputs_manifest_sha256": str(approval.get("outputs_manifest_sha256") or ""),
            "approved_by": str(approval.get("approved_by") or ""),
        },
    }
    return 200, obj


def operator_order_review(base_workdir: str, owner_id: str, order_id: str) -> JsonResult:
    """Human review packet (A2.2) — bounded, read-only, plain-text projection."""
    from studio.operator.approval_queue_v1 import resolve_owner_workdir
    from studio.operator.review_packet_v1 import build_review_packet

    workdir = resolve_owner_workdir(base_workdir, owner_id)
    if workdir is None:
        return _forbidden()
    if not _order_exists(workdir, order_id) or not _order_is_agent_order(workdir, order_id):
        return _forbidden()
    return 200, build_review_packet(base_workdir, str(owner_id), workdir, order_id)


def operator_order_approve(
    base_workdir: str,
    owner_id: str,
    order_id: str,
    *,
    auth_on: bool,
    approver: str,
    body: Any,
) -> JsonResult:
    """Cross-tenant operator approval — resolves the customer workdir from the
    verified registry, then defers to the shared reviewed_approval SSOT."""
    from studio.operator.approval_queue_v1 import resolve_owner_workdir

    workdir = resolve_owner_workdir(base_workdir, owner_id)
    if workdir is None:
        return _forbidden()
    # The operator route already verified admin (is_admin=True).
    return reviewed_approval(
        workdir, order_id,
        base_workdir=base_workdir, owner_id=str(owner_id),
        auth_on=auth_on, is_admin=True, approver=approver, body=body,
    )


def route_operator_get(
    base_workdir: str,
    path: str,
    *,
    auth_on: bool,
    is_admin: bool,
    query: Optional[Dict[str, Any]] = None,
) -> Optional[Tuple[int, bytes, str, Optional[Dict[str, str]]]]:
    """Dispatch GET /agent/operator/... — pure reads."""
    parts = [p for p in path.strip("/").split("/") if p]
    if len(parts) < 3 or parts[0] != "agent" or parts[1] != "operator":
        return None

    def _json(code: int, obj: Dict[str, Any]):
        return code, json.dumps(obj, indent=2, sort_keys=True).encode("utf-8"), "application/json; charset=utf-8", None

    if not _operator_authorized(auth_on=auth_on, is_admin=is_admin):
        return _json(403, {"status": "error", "code": "forbidden"})

    q = query or {}

    def _q1(key: str):
        v = q.get(key)
        if isinstance(v, list):
            return v[0] if v else None
        return v

    if parts == ["agent", "operator", "approval-queue"]:
        code, obj = operator_queue(base_workdir, limit=_q1("limit"), offset=_q1("offset"))
        return _json(code, obj)
    if len(parts) == 6 and parts[2] == "orders" and parts[5] == "status":
        code, obj = operator_order_status(base_workdir, parts[3], parts[4])
        return _json(code, obj)
    if len(parts) == 6 and parts[2] == "orders" and parts[5] == "review":
        code, obj = operator_order_review(base_workdir, parts[3], parts[4])
        if code == 200 and obj.get("schema") == "agent_operator_review_packet_v1":
            # Serialize compactly: the packet's 64 KB budget is enforced over
            # exactly these bytes (pretty JSON would inflate past the limit).
            from studio.operator.review_packet_v1 import packet_response_bytes

            return code, packet_response_bytes(obj), "application/json; charset=utf-8", None
        return _json(code, obj)
    if len(parts) == 6 and parts[2] == "orders" and parts[5] == "action":
        code, obj = operator_order_action_detail(base_workdir, parts[3], parts[4])
        return _json(code, obj)
    return None


def route_operator_post(
    base_workdir: str,
    path: str,
    *,
    auth_on: bool,
    is_admin: bool,
    approver: str,
    body: Any = None,
) -> Optional[Tuple[int, bytes, str, Optional[Dict[str, str]]]]:
    """Dispatch POST /agent/operator/... — delegated writes."""
    parts = [p for p in path.strip("/").split("/") if p]
    if len(parts) < 3 or parts[0] != "agent" or parts[1] != "operator":
        return None

    def _json(code: int, obj: Dict[str, Any]):
        return code, json.dumps(obj, indent=2, sort_keys=True).encode("utf-8"), "application/json; charset=utf-8", None

    if not _operator_authorized(auth_on=auth_on, is_admin=is_admin):
        return _json(403, {"status": "error", "code": "forbidden"})

    if len(parts) == 6 and parts[2] == "orders" and parts[5] == "approve":
        code, obj = operator_order_approve(
            base_workdir, parts[3], parts[4], auth_on=auth_on, approver=approver, body=body
        )
        return _json(code, obj)
    if len(parts) == 6 and parts[2] == "orders" and parts[5] == "retry-action":
        code, obj = operator_order_retry_action(base_workdir, parts[3], parts[4])
        return _json(code, obj)
    return None


def route_agent_get(workdir: str, path: str) -> Optional[Tuple[int, bytes, str, Optional[Dict[str, str]]]]:
    """Dispatch GET /agent/... routes. Returns None when the path is not ours."""
    parts = [p for p in path.strip("/").split("/") if p]
    if len(parts) != 4 or parts[0] != "agent" or parts[1] != "orders":
        return None
    oid = parts[2]
    if parts[3] == "status":
        code, obj = agent_order_status(workdir, oid)
        return code, json.dumps(obj, indent=2, sort_keys=True).encode("utf-8"), "application/json; charset=utf-8", None
    if parts[3] == "bundle":
        return agent_order_bundle(workdir, oid)
    if parts[3] == "action-status":
        code, obj = agent_order_action_status(workdir, oid)
        return code, json.dumps(obj, indent=2, sort_keys=True).encode("utf-8"), "application/json; charset=utf-8", None
    return None


def route_agent_post(
    workdir: str,
    path: str,
    body: Any,
    *,
    auth_on: bool,
    is_admin: bool,
    approver: str,
) -> Optional[Tuple[int, bytes, str, Optional[Dict[str, str]]]]:
    """Dispatch POST /agent/... routes. Returns None when the path is not ours."""
    parts = [p for p in path.strip("/").split("/") if p]
    if len(parts) != 4 or parts[0] != "agent" or parts[1] != "orders":
        return None
    oid = parts[2]
    if parts[3] == "run":
        code, obj = agent_order_run(workdir, oid, body)
    elif parts[3] == "approve":
        # A2.2.1: the legacy per-order approve is NOT a review bypass — it uses
        # the same reviewed_approval SSOT and body contract as the operator
        # route (owner label empty; the packet decision uses this workdir).
        code, obj = reviewed_approval(
            workdir, oid,
            base_workdir=workdir, owner_id="",
            auth_on=auth_on, is_admin=is_admin, approver=approver, body=body,
        )
    elif parts[3] == "finalize":
        code, obj = agent_order_finalize(workdir, oid)
    elif parts[3] == "downloaded":
        code, obj = agent_order_downloaded(workdir, oid)
    elif parts[3] == "revise":
        code, obj = agent_order_revise(workdir, oid)
    elif parts[3] == "dispatch":
        code, obj = agent_order_dispatch(workdir, oid)
    else:
        return None
    return code, json.dumps(obj, indent=2, sort_keys=True).encode("utf-8"), "application/json; charset=utf-8", None
