"""Client Intake Agent V1 — deterministic production runner (AGENT_SERVICE_MVP,
authority-hardened in A1.1).

Processes a structured client intake for an existing Studio order and produces
draft artifacts under `workdir/agent/<order_id>/`:

  intake.json                       normalized copy of the submitted intake
  discovery.json                    normalized discovery document
  risk_report.json                  rule-based risk classification
  agent_contract.json               validated agent contract instance
  outputs/scope.md                  scope draft
  outputs/missing_information.json  open questions (never invented answers)
  outputs/project_checklist.md      project checklist
  outputs/client_reply_draft.md     reply draft (never sent automatically)
  outputs/escalation_decision.json  escalation decision
  outputs/approval_state.json       human approval state (server truth mirror)
  runs/<run_id>/result.json         canonical run result (idempotency source)

Hard rules:
- deterministic local path: no network, no LLM, no API key, no clock
- missing input is never invented; it blocks the run (AGENT_RUN_BLOCKED_INPUT)
- nothing is ever sent automatically and no external system is modified
- fail-closed: unexpected internal errors produce AGENT_RUN_FAILED with a
  stable error class code (never raw exception text in customer surfaces)

Authority rules (A1.1):
- run identity is VERSIONED: run_id = sha256(agent_id, implementation version,
  contract version, normalized intake, requested mode, order revision) — a
  change to any of these can never reuse a stale cached result
- the run marker is CLAIMED (O_EXCL) BEFORE any side effect (phase write,
  intake write, outputs, log); exactly one worker executes a run, competing
  callers get duplicate/in-progress and never touch foreign outputs
- marker lifecycle CLAIMED → COMMITTED | FAILED; a stale CLAIMED marker
  (crash) or a FAILED attempt is deterministically reclaimed and re-executed,
  so a marker without a result can never permanently block an order
- every mark_phase() result is checked; an invalid transition fails closed
  (no further outputs, no PASS log, customer-safe reason code)
- once an order is APPROVED (or delivered), new runs are rejected with
  `revision_required`; work continues only via the explicit server-side
  start_revision() path

Concurrency note: cross-thread exclusion uses the O_EXCL claim + an in-process
active-run registry. Cross-process safety relies on the existing deployment
contract of one Studio API server per workdir (studio/http_api.py is the
single writer of its work root).
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps
from studio.agents.order_phases_v1 import begin_run, get_approval, get_revision, mark_phase
from studio.contracts.agent_contract_v1 import validate_agent_contract
from studio.discovery.scope_document_v1 import (
    AGENT_ID,
    build_agent_contract,
    build_client_reply_draft,
    build_project_checklist,
    build_scope_markdown,
)
from studio.discovery.workflow_discovery_v1 import (
    missing_information_questions,
    normalize_discovery,
)
from studio.monitoring.agent_run_log_v1 import (
    RC_MARKER_MALFORMED,
    RUN_STATE_COMMITTED,
    RUN_STATE_FAILED,
    RUN_STATE_MALFORMED,
    build_run_record,
    claim_run,
    commit_run_record,
    next_run_seq,
    read_run_marker,
    reclaim_run,
)
from studio.risk.agent_risk_classifier_v1 import classify_agent_risk

# Bump when the workflow semantics change; part of the run identity, so a new
# implementation can never serve a stale cached result.
AGENT_IMPL_VERSION = 2
CONTRACT_VERSION = 1

AI_MODE = {
    "schema": "ai_mode_v1",
    "ai_mode": "deterministic_local",
    "detail": "deterministic local workflow; optional AI adapter not configured",
    "model": "",
}

# In-process registry of runs currently being executed (see concurrency note).
# The workdir is part of the identity: authenticated customers may legitimately
# use the same order id and intake in separate per-user workdirs.
_ACTIVE_RUNS: set[tuple[str, str]] = set()
_ACTIVE_LOCK = threading.Lock()


def _active_run_key(workdir: str, run_id: str) -> tuple[str, str]:
    return os.path.normcase(os.path.realpath(workdir)), str(run_id)


class _PhaseAuthorityError(RuntimeError):
    """Raised when a phase transition is rejected; carries a stable code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = str(code or "invalid_transition")


def agent_dir(workdir: str, order_id: str) -> str:
    return os.path.join(workdir, "agent", str(order_id))


def compute_run_id(
    order_id: str,
    intake_payload: Any,
    requested_mode: str = "human_review_required",
    *,
    revision: int = 0,
    impl_version: int = AGENT_IMPL_VERSION,
    contract_version: int = CONTRACT_VERSION,
) -> str:
    """Versioned, deterministic run identity (see module docstring)."""
    normalized = normalize_discovery(intake_payload)
    seed = canonical_dumps(
        {
            "agent_id": AGENT_ID,
            "order_id": str(order_id),
            "impl_version": int(impl_version),
            "contract_version": int(contract_version),
            "normalized_intake": normalized,
            "requested_mode": str(requested_mode),
            "revision": int(revision),
        }
    ).encode("utf-8")
    return hashlib.sha256(seed).hexdigest()[:16]


def _write_text(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content.replace("\r\n", "\n").replace("\r", "\n"))


def _write_json(path: str, obj: Any) -> None:
    _write_text(path, canonical_dumps(obj) + "\n")


def _result_path(workdir: str, order_id: str, run_id: str) -> str:
    return os.path.join(agent_dir(workdir, order_id), "runs", run_id, "result.json")


def load_run_result(workdir: str, order_id: str, run_id: str) -> Optional[Dict[str, Any]]:
    p = _result_path(workdir, order_id, run_id)
    if not os.path.isfile(p):
        return None
    try:
        obj = json.loads(open(p, "r", encoding="utf-8").read())
        return obj if isinstance(obj, dict) else None
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        return None


def _stored_or_missing(workdir: str, oid: str, run_id: str) -> Dict[str, Any]:
    stored = load_run_result(workdir, oid, run_id)
    if stored is not None:
        out = dict(stored)
        out["duplicate"] = True
        return out
    return {
        "ok": False,
        "run_id": run_id,
        "order_id": oid,
        "verdict": "AGENT_RUN_FAILED",
        "reason_codes": ["run_result_missing"],
        "duplicate": True,
    }


def _in_progress(oid: str, run_id: str) -> Dict[str, Any]:
    return {
        "ok": False,
        "run_id": run_id,
        "order_id": oid,
        "verdict": "",
        "status": "in_progress",
        "reason_codes": ["run_in_progress"],
        "duplicate": True,
    }


def _rejected(oid: str, run_id: str, code: str) -> Dict[str, Any]:
    return {
        "ok": False,
        "run_id": run_id,
        "order_id": oid,
        "verdict": "",
        "status": "rejected",
        "reason_codes": [code],
        "duplicate": False,
    }


def run_client_intake_agent(
    workdir: str,
    order_id: str,
    intake_payload: Any,
    *,
    requested_mode: str = "human_review_required",
) -> Dict[str, Any]:
    """Execute one deterministic agent run. Returns a canonical result dict."""
    oid = str(order_id or "")
    revision = get_revision(workdir, oid)
    run_id = compute_run_id(oid, intake_payload, requested_mode, revision=revision)
    active_key = _active_run_key(workdir, run_id)

    # Post-approval work needs an explicit revision (read-only pre-check;
    # begin_run() re-checks authoritatively after the claim).
    from studio.agents.order_phases_v1 import get_phase, phase_rank

    cur_phase = get_phase(workdir, oid)
    if cur_phase and phase_rank(cur_phase) >= phase_rank("APPROVED"):
        marker = read_run_marker(workdir, run_id)
        if marker is not None and marker["state"] == RUN_STATE_COMMITTED:
            return _stored_or_missing(workdir, oid, run_id)
        return _rejected(oid, run_id, "revision_required")

    # Admission is atomic w.r.t. this process: marker inspection, claim (or
    # recovery reclaim) and active-registry registration happen under one
    # lock, so a freshly claimed run can never be mistaken for crash debris
    # by a sibling thread.
    with _ACTIVE_LOCK:
        marker = read_run_marker(workdir, run_id)
        if marker is not None and marker["state"] == RUN_STATE_COMMITTED:
            # Immutable: committed runs are served verbatim, never re-executed.
            return _stored_or_missing(workdir, oid, run_id)
        if marker is not None and marker["state"] == RUN_STATE_MALFORMED:
            # Corrupted authority bytes: fail closed, no reclaim, no side
            # effects. Operator intervention is the only recovery.
            return _rejected(oid, run_id, RC_MARKER_MALFORMED)
        if active_key in _ACTIVE_RUNS:
            return _in_progress(oid, run_id)
        if marker is None:
            if not claim_run(workdir, run_id):
                # Lost a cross-process race; answer deterministically.
                marker2 = read_run_marker(workdir, run_id)
                if marker2 is not None and marker2["state"] == RUN_STATE_COMMITTED:
                    return _stored_or_missing(workdir, oid, run_id)
                return _in_progress(oid, run_id)
        else:
            # Stale CLAIMED (crash debris) or FAILED (retryable): reclaim.
            rc = reclaim_run(workdir, run_id)
            if not rc.get("ok"):
                if str(rc.get("code")) == "already_committed":
                    return _stored_or_missing(workdir, oid, run_id)
                if str(rc.get("code")) == RC_MARKER_MALFORMED:
                    return _rejected(oid, run_id, RC_MARKER_MALFORMED)
                return _in_progress(oid, run_id)
        _ACTIVE_RUNS.add(active_key)

    try:
        try:
            result = _execute(workdir, oid, intake_payload, requested_mode, run_id)
        except _PhaseAuthorityError as e:
            result = _fail_closed(workdir, oid, run_id, reason_code=e.code, error_code=f"phase_authority:{e.code}")
        except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
            result = _fail_closed(
                workdir, oid, run_id,
                reason_code="internal_error",
                error_code=f"internal_error:{e.__class__.__name__}",
            )
    finally:
        with _ACTIVE_LOCK:
            _ACTIVE_RUNS.discard(active_key)
    return result


def _fail_closed(workdir: str, oid: str, run_id: str, *, reason_code: str, error_code: str) -> Dict[str, Any]:
    """Commit a FAILED attempt: no PASS log, customer-safe reason code only."""
    seq = next_run_seq(workdir)
    record = build_run_record(
        run_id=run_id,
        order_id=oid,
        agent_id=AGENT_ID,
        started_at=seq,
        finished_at=seq,
        inputs_present=[],
        steps_completed=[],
        outputs_created=[],
        escalations=["human_approval_required"],
        errors=[error_code],
        approval_state="human_approval_required",
        verdict="AGENT_RUN_FAILED",
    )
    result = {
        "ok": False,
        "run_id": run_id,
        "order_id": oid,
        "agent_id": AGENT_ID,
        "verdict": "AGENT_RUN_FAILED",
        "escalations": ["human_approval_required"],
        "missing": [],
        "outputs_created": [],
        "reason_codes": [reason_code],
        "approval_state": "human_approval_required",
        "duplicate": False,
    }
    try:
        _write_json(_result_path(workdir, oid, run_id), result)
    except OSError:
        pass
    commit_run_record(workdir, record, state=RUN_STATE_FAILED)
    return result


def _checked_phase(workdir: str, oid: str, phase: str) -> None:
    res = mark_phase(workdir, oid, phase)
    if not res.get("ok"):
        raise _PhaseAuthorityError(str(res.get("code") or "invalid_transition"))


def _execute(
    workdir: str,
    oid: str,
    intake_payload: Any,
    requested_mode: str,
    run_id: str,
) -> Dict[str, Any]:
    adir = agent_dir(workdir, oid)
    outputs_dir = os.path.join(adir, "outputs")
    steps: List[str] = []
    outputs: List[str] = []
    escalations: List[str] = ["human_approval_required"]

    seq_start = next_run_seq(workdir)

    # Authoritative workflow entry (audited iteration reset or rejection).
    entry = begin_run(workdir, oid)
    if not entry.get("ok"):
        raise _PhaseAuthorityError(str(entry.get("code") or "invalid_transition"))

    _write_json(os.path.join(adir, "intake.json"), intake_payload)

    # Step 1: normalize intake.
    norm = normalize_discovery(intake_payload)
    steps.append("normalize_intake")
    inputs_present = sorted(str(k) for k in intake_payload.keys()) if isinstance(intake_payload, dict) else []

    if norm["missing"] or not norm["ok"]:
        # Blocked on input: never invent data, surface questions instead.
        questions = missing_information_questions(list(norm["missing"]))
        _write_json(
            os.path.join(outputs_dir, "missing_information.json"),
            {
                "schema": "agent_missing_information_v1",
                "missing_fields": list(norm["missing"]),
                "questions": questions,
            },
        )
        outputs.append("outputs/missing_information.json")
        escalations.append("missing_input")
        return _finish(
            workdir, oid, run_id, seq_start,
            inputs_present=inputs_present,
            steps=steps,
            outputs=outputs,
            escalations=escalations,
            errors=[],
            verdict="AGENT_RUN_BLOCKED_INPUT",
            reason_codes=list(norm["reason_codes"]),
        )

    discovery = dict(norm["discovery"])
    _write_json(os.path.join(adir, "discovery.json"), discovery)
    _checked_phase(workdir, oid, "DISCOVERY_COMPLETE")

    # Step 2: risk classification (rule-based, deterministic).
    risk = classify_agent_risk(discovery, requested_mode=requested_mode)
    steps.append("classify_risk")
    _write_json(os.path.join(adir, "risk_report.json"), risk)
    if risk.get("blocked"):
        escalations.append("policy_blocked")

    # Step 3: agent contract (always human_review_required in this phase).
    contract = build_agent_contract(discovery, risk)
    verdict_check = validate_agent_contract(contract)
    steps.append("build_contract")
    if not verdict_check["ok"]:
        # A generated contract must always validate; failing closed here.
        return _finish(
            workdir, oid, run_id, seq_start,
            inputs_present=inputs_present,
            steps=steps,
            outputs=outputs,
            escalations=escalations,
            errors=["contract_validation_failed"],
            verdict="AGENT_RUN_FAILED",
            reason_codes=list(verdict_check["reason_codes"]),
        )
    _write_json(os.path.join(adir, "agent_contract.json"), contract)
    _checked_phase(workdir, oid, "CONTRACT_READY")
    steps.append("validate_contract")
    _checked_phase(workdir, oid, "VALIDATION_COMPLETE")

    # Step 4: draft outputs (drafts only; nothing is sent automatically).
    missing_qs = missing_information_questions([])
    ambiguous = list(norm["ambiguous"])
    if ambiguous:
        escalations.append("ambiguous_scope")
        missing_qs = [
            "Please clarify: " + f.replace("_", " ") for f in ambiguous
        ]

    _write_text(os.path.join(outputs_dir, "scope.md"), build_scope_markdown(discovery, risk))
    outputs.append("outputs/scope.md")
    steps.append("draft_scope")

    _write_json(
        os.path.join(outputs_dir, "missing_information.json"),
        {
            "schema": "agent_missing_information_v1",
            "missing_fields": [],
            "questions": missing_qs,
            "ambiguous_fields": ambiguous,
        },
    )
    outputs.append("outputs/missing_information.json")
    steps.append("list_missing_information")

    _write_text(
        os.path.join(outputs_dir, "project_checklist.md"), build_project_checklist(discovery)
    )
    outputs.append("outputs/project_checklist.md")
    steps.append("draft_project_checklist")

    _write_text(
        os.path.join(outputs_dir, "client_reply_draft.md"),
        build_client_reply_draft(discovery, missing_qs),
    )
    outputs.append("outputs/client_reply_draft.md")
    steps.append("draft_client_reply")

    decision = "escalate_to_human" if (ambiguous or risk.get("blocked")) else "proceed_to_approval"
    _write_json(
        os.path.join(outputs_dir, "escalation_decision.json"),
        {
            "schema": "agent_escalation_decision_v1",
            "escalations": sorted(set(escalations)),
            "decision": decision,
        },
    )
    outputs.append("outputs/escalation_decision.json")
    steps.append("decide_escalation")

    _write_json(os.path.join(adir, "ai_mode.json"), AI_MODE)

    _checked_phase(workdir, oid, "AWAITING_HUMAN_APPROVAL")
    steps.append("await_human_approval")

    verdict = "AGENT_RUN_ESCALATED" if (ambiguous or risk.get("blocked")) else "AGENT_RUN_PASS"
    reason_codes = list(norm["reason_codes"]) + list(risk.get("blocked_reason_codes") or [])
    return _finish(
        workdir, oid, run_id, seq_start,
        inputs_present=inputs_present,
        steps=steps,
        outputs=outputs,
        escalations=escalations,
        errors=[],
        verdict=verdict,
        reason_codes=reason_codes,
    )


def _finish(
    workdir: str,
    oid: str,
    run_id: str,
    seq_start: int,
    *,
    inputs_present: List[str],
    steps: List[str],
    outputs: List[str],
    escalations: List[str],
    errors: List[str],
    verdict: str,
    reason_codes: List[str],
) -> Dict[str, Any]:
    approval = get_approval(workdir, oid)
    approval_state = "approved" if approval.get("approved") else "human_approval_required"
    _write_json(
        os.path.join(agent_dir(workdir, oid), "outputs", "approval_state.json"),
        {
            "schema": "agent_approval_state_v1",
            "state": approval_state,
            "approved_by": str(approval.get("approved_by") or ""),
        },
    )
    if "outputs/approval_state.json" not in outputs:
        outputs.append("outputs/approval_state.json")

    seq_end = next_run_seq(workdir)
    record = build_run_record(
        run_id=run_id,
        order_id=oid,
        agent_id=AGENT_ID,
        started_at=seq_start,
        finished_at=seq_end,
        inputs_present=inputs_present,
        steps_completed=steps,
        outputs_created=sorted(outputs),
        escalations=escalations,
        errors=errors,
        approval_state=approval_state,
        verdict=verdict,
    )

    result = {
        "ok": verdict in ("AGENT_RUN_PASS", "AGENT_RUN_ESCALATED"),
        "run_id": run_id,
        "order_id": oid,
        "agent_id": AGENT_ID,
        "verdict": verdict,
        "escalations": sorted(set(escalations)),
        "missing": [c.split(":", 1)[1] for c in reason_codes if c.startswith("missing_input:")],
        "outputs_created": sorted(outputs),
        "reason_codes": reason_codes,
        "approval_state": approval_state,
        "duplicate": False,
    }
    # Result first, then the marker settles: a COMMITTED marker implies the
    # stored result exists. A crash in between leaves CLAIMED debris that the
    # deterministic reclaim path re-executes idempotently.
    _write_json(_result_path(workdir, oid, run_id), result)
    state = RUN_STATE_FAILED if verdict == "AGENT_RUN_FAILED" else RUN_STATE_COMMITTED
    commit_run_record(workdir, record, state=state)
    return result
