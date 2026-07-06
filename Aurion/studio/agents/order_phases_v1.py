"""Agent order phases V1 (AGENT_SERVICE_MVP, hardened in A1.1, deterministic
persistence closure in A1.2).

The repo's canonical order lifecycle (studio/order_lifecycle.py) stays the
commercial truth (CREATED → PAID → BUILT → VERIFIED → DOWNLOADED). Agent
orders additionally track a strict-step workflow phase machine:

  INTAKE_RECEIVED → DISCOVERY_COMPLETE → CONTRACT_READY → VALIDATION_COMPLETE
    → AWAITING_HUMAN_APPROVAL → APPROVED → DELIVERY_READY

Authority rules (A1.1):
- transitions advance exactly one step; anything else is rejected
  (reason code `invalid_transition`) and callers MUST fail closed
- APPROVED is only reachable through record_human_approval()
- every phase write is appended to an audit log
  (`.aurion/logs/agent_phase_audit.jsonl`, logical sequence, no time)
- pre-approval iteration: begin_run() may reset the workflow to
  INTAKE_RECEIVED, but only while the phase is BELOW APPROVED (audited as
  kind="iteration"); there is no implicit reset anywhere else
- post-approval work requires start_revision(): revision number increments,
  the stored human approval is voided (kept in history), and the workflow
  returns to INTAKE_RECEIVED (audited as kind="revision")
- a human approval is BOUND to the artifacts it approved: run_id,
  contract_sha256 and outputs_manifest_sha256 are captured at approval time
  (studio/agents/artifact_binding_v1.py); delivery must verify the binding

Persistence rules (A1.2):
- every public operation holds the shared per-workdir lock
  (studio/persistence/locks_v1.py) for its ENTIRE read-modify-write, so
  concurrent operations on different orders in the same workdir can never
  lose each other's updates and no wall-clock retry is needed anywhere
- a malformed authority store is NEVER treated as an empty/fresh store:
  writes fail closed with reason code `authority_store_malformed`, reads
  raise MalformedAuthorityState (mapped upstream to a customer-safe 500)

Storage mirrors the order_lifecycle pattern
(`.aurion/status/agent_orders_status.json`, atomic canonical writes).
"""

from __future__ import annotations

import os
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps
from studio.persistence.locks_v1 import (
    MalformedAuthorityState,
    append_line,
    read_json,
    read_status,
    workdir_lock,
    write_atomic_text,
)

PHASES = (
    "INTAKE_RECEIVED",
    "DISCOVERY_COMPLETE",
    "CONTRACT_READY",
    "VALIDATION_COMPLETE",
    "AWAITING_HUMAN_APPROVAL",
    "APPROVED",
    "DELIVERY_READY",
)

RC_INVALID_TRANSITION = "invalid_transition"
RC_UNKNOWN_PHASE = "unknown_phase"
RC_APPROVAL_ONLY_VIA_API = "approval_only_via_approval_api"
RC_REVISION_REQUIRED = "revision_required"
RC_STORE_MALFORMED = "authority_store_malformed"


def _status_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "status", "agent_orders_status.json")


def _approvals_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "status", "agent_approvals.json")


def _phase_audit_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "logs", "agent_phase_audit.jsonl")


def _load_store(workdir: str, path: str) -> Dict[str, Any]:
    """Locked authority read. MISSING → {}. MALFORMED → raises (fail closed;
    a malformed store must never masquerade as a fresh one)."""
    res = read_json(workdir, path)
    if res["status"] == read_status.MALFORMED:
        raise MalformedAuthorityState(RC_STORE_MALFORMED)
    return dict(res["obj"] or {})


def _save_store(workdir: str, path: str, obj: Dict[str, Any]) -> None:
    write_atomic_text(workdir, path, canonical_dumps(obj))


def _append_phase_audit(workdir: str, event: Dict[str, Any]) -> None:
    # Audit must never break the main flow.
    try:
        append_line(workdir, _phase_audit_path(workdir), canonical_dumps(event))
    except OSError:
        return


def phase_rank(phase: str) -> int:
    try:
        return PHASES.index(str(phase or ""))
    except ValueError:
        return -1


def _order_record(workdir: str, order_id: str) -> Dict[str, Any]:
    st = _load_store(workdir, _status_path(workdir))
    rec = st.get(str(order_id))
    if not isinstance(rec, dict):
        return {}
    return rec


def get_phase(workdir: str, order_id: str) -> str:
    v = _order_record(workdir, order_id).get("phase")
    return v if isinstance(v, str) and v in PHASES else ""


def get_revision(workdir: str, order_id: str) -> int:
    v = _order_record(workdir, order_id).get("revision")
    return int(v) if isinstance(v, int) and v >= 0 else 0


def _write_order_record(workdir: str, order_id: str, *, phase: str, revision: int, kind: str, prev: str) -> None:
    with workdir_lock(workdir):
        st = _load_store(workdir, _status_path(workdir))
        st[str(order_id)] = {"phase": phase, "revision": int(revision)}
        _save_store(workdir, _status_path(workdir), st)
        _append_phase_audit(
            workdir,
            {
                "schema": "agent_phase_audit_v1",
                "order_id": str(order_id),
                "from": prev,
                "to": phase,
                "revision": int(revision),
                "kind": kind,
            },
        )


def mark_phase(workdir: str, order_id: str, phase: str) -> Dict[str, Any]:
    """Strict-step transition. Returns {ok, phase, code}.

    Callers MUST check `ok` and fail closed on `invalid_transition`.
    - first phase must be INTAKE_RECEIVED
    - later phases must advance exactly one step
    - re-marking the current phase is an idempotent success
    - APPROVED is rejected here (only record_human_approval may set it)
    """
    oid = str(order_id or "")
    want = str(phase or "")
    with workdir_lock(workdir):
        try:
            cur = get_phase(workdir, oid) if oid else ""
        except MalformedAuthorityState:
            return {"ok": False, "phase": "", "code": RC_STORE_MALFORMED}
        if not oid or want not in PHASES:
            return {"ok": False, "phase": cur, "code": RC_UNKNOWN_PHASE}
        if want == "APPROVED":
            return {"ok": False, "phase": cur, "code": RC_APPROVAL_ONLY_VIA_API}

        cur_rank = phase_rank(cur) if cur else -1
        want_rank = phase_rank(want)

        if want_rank == cur_rank:
            return {"ok": True, "phase": cur, "code": ""}
        if want_rank != cur_rank + 1:
            return {"ok": False, "phase": cur, "code": RC_INVALID_TRANSITION}

        _write_order_record(
            workdir, oid, phase=want, revision=get_revision(workdir, oid), kind="step", prev=cur
        )
        return {"ok": True, "phase": want, "code": ""}


def begin_run(workdir: str, order_id: str) -> Dict[str, Any]:
    """Authorize the start of an agent run. Returns {ok, phase, code, revision}.

    - phase below APPROVED (or unset): audited iteration reset to
      INTAKE_RECEIVED (pre-approval re-runs are part of the product)
    - phase APPROVED or DELIVERY_READY: rejected with `revision_required`;
      the caller must go through start_revision() first
    """
    oid = str(order_id or "")
    if not oid:
        return {"ok": False, "phase": "", "code": RC_UNKNOWN_PHASE, "revision": 0}
    with workdir_lock(workdir):
        try:
            cur = get_phase(workdir, oid)
            revision = get_revision(workdir, oid)
        except MalformedAuthorityState:
            return {"ok": False, "phase": "", "code": RC_STORE_MALFORMED, "revision": 0}
        if cur and phase_rank(cur) >= phase_rank("APPROVED"):
            return {"ok": False, "phase": cur, "code": RC_REVISION_REQUIRED, "revision": revision}
        if cur != "INTAKE_RECEIVED":
            _write_order_record(
                workdir, oid, phase="INTAKE_RECEIVED", revision=revision, kind="iteration", prev=cur
            )
        return {"ok": True, "phase": "INTAKE_RECEIVED", "code": "", "revision": revision}


def start_revision(workdir: str, order_id: str) -> Dict[str, Any]:
    """Explicit server-side path to reopen an order after approval/delivery.

    - increments the order revision number
    - voids the stored human approval (kept in approval history for audit)
    - returns the workflow to INTAKE_RECEIVED (audited as kind="revision")

    Idempotence: each call is a NEW revision by design (an explicit business
    action), but calling it on an order that never ran is rejected.
    """
    oid = str(order_id or "")
    with workdir_lock(workdir):
        try:
            cur = get_phase(workdir, oid) if oid else ""
            if not oid or not cur:
                return {"ok": False, "code": RC_UNKNOWN_PHASE,
                        "revision": get_revision(workdir, oid) if oid else 0}

            revision = get_revision(workdir, oid) + 1

            # Void the approval, preserving history.
            ap = _load_store(workdir, _approvals_path(workdir))
        except MalformedAuthorityState:
            return {"ok": False, "code": RC_STORE_MALFORMED, "revision": 0}
        rec = ap.get(oid)
        if isinstance(rec, dict) and rec.get("approved") is True:
            history = rec.get("history")
            history = list(history) if isinstance(history, list) else []
            voided = {k: v for k, v in rec.items() if k != "history"}
            voided["voided_by_revision"] = revision
            history.append(voided)
            ap[oid] = {"approved": False, "history": history}
            _save_store(workdir, _approvals_path(workdir), ap)

        _write_order_record(
            workdir, oid, phase="INTAKE_RECEIVED", revision=revision, kind="revision", prev=cur
        )
        return {"ok": True, "code": "", "revision": revision}


def get_approval(workdir: str, order_id: str) -> Dict[str, Any]:
    """Current approval record incl. its artifact binding. Read-only."""
    ap = _load_store(workdir, _approvals_path(workdir))
    rec = ap.get(str(order_id))
    if isinstance(rec, dict) and rec.get("approved") is True:
        return {
            "approved": True,
            "approved_by": str(rec.get("approved_by") or ""),
            "approval_seq": int(rec.get("approval_seq") or 0),
            "run_id": str(rec.get("run_id") or ""),
            "contract_sha256": str(rec.get("contract_sha256") or ""),
            "outputs_manifest_sha256": str(rec.get("outputs_manifest_sha256") or ""),
        }
    return {
        "approved": False,
        "approved_by": "",
        "approval_seq": 0,
        "run_id": "",
        "contract_sha256": "",
        "outputs_manifest_sha256": "",
    }


def record_human_approval(workdir: str, order_id: str, *, approved_by: str, approval_seq: int) -> Dict[str, Any]:
    """Record a human approval BOUND to the exact artifacts being approved.

    Captures {order_id, run_id, contract_sha256, outputs_manifest_sha256,
    approved_by, approval_seq}. Requires phase AWAITING_HUMAN_APPROVAL.
    Idempotent: an already approved order returns the existing record.
    """
    oid = str(order_id or "")
    with workdir_lock(workdir):
        try:
            existing = get_approval(workdir, oid) if oid else {"approved": False}
            cur = get_phase(workdir, oid) if oid else ""
        except MalformedAuthorityState:
            return {"ok": False, "code": RC_STORE_MALFORMED, "approval": {"approved": False}}
        if not oid:
            return {"ok": False, "code": RC_INVALID_TRANSITION, "approval": existing}

        if existing.get("approved") is True:
            # Crash recovery: an approval written just before the phase write
            # crashed leaves phase == AWAITING_HUMAN_APPROVAL with a stored
            # approval. Re-approving is the idempotent healing path.
            if cur == "AWAITING_HUMAN_APPROVAL":
                _write_order_record(
                    workdir, oid, phase="APPROVED", revision=get_revision(workdir, oid),
                    kind="approval_recovery", prev=cur,
                )
            return {"ok": True, "code": "", "approval": existing, "duplicate": True}

        if cur != "AWAITING_HUMAN_APPROVAL":
            return {"ok": False, "code": RC_INVALID_TRANSITION, "approval": existing}

        from studio.agents.artifact_binding_v1 import compute_artifact_binding

        binding = compute_artifact_binding(workdir, oid)
        if not binding.get("run_id") or not binding.get("contract_sha256"):
            # Nothing concrete to approve — refuse rather than record a floating approval.
            return {"ok": False, "code": RC_INVALID_TRANSITION, "approval": existing}

        rec = {
            "approved": True,
            "order_id": oid,
            "approved_by": str(approved_by or "local_operator"),
            "approval_seq": int(approval_seq),
            "run_id": binding["run_id"],
            "contract_sha256": binding["contract_sha256"],
            "outputs_manifest_sha256": binding["outputs_manifest_sha256"],
        }
        ap = _load_store(workdir, _approvals_path(workdir))
        prev = ap.get(oid)
        history = []
        if isinstance(prev, dict) and isinstance(prev.get("history"), list):
            history = list(prev["history"])
        rec["history"] = history
        ap[oid] = rec
        _save_store(workdir, _approvals_path(workdir), ap)

        _write_order_record(
            workdir, oid, phase="APPROVED", revision=get_revision(workdir, oid), kind="approval", prev=cur
        )
        out = {k: v for k, v in rec.items() if k != "history"}
        return {"ok": True, "code": "", "approval": out, "duplicate": False}
