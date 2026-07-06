"""Operator review packet V1 (A2.2).

A safe, bounded, read-only projection of everything a human operator must
actually READ before approving an agent run: scope draft, proposed client
reply, checklist, open questions, escalations, contract limitations, risk and
the exact artifact binding (run_id + contract/outputs SHA-256) the approval
will be conditioned on.

Sources are the existing per-order artifacts only:
  agent_contract.json, scope.md, outputs/client_reply_draft.md,
  outputs/project_checklist.md, outputs/missing_information.json,
  outputs/escalation_decision.json, latest run record + artifact binding.

Safety rules:
- plain text only (Markdown returned verbatim as text; the UI renders it via
  textContent — no HTML is ever generated from file content)
- never: raw intake, tokens/passwords, filesystem paths, exception text,
  unbounded logs
- hard limits: MAX_DOC_BYTES per document, MAX_PACKET_BYTES per packet;
  an oversized / invalid-UTF-8 / malformed source never gets silently
  truncated (a shortened document could change the meaning of what is being
  approved) — instead the packet carries a stable attention code and
  approvable=false
- GET is a pure read: byte-identical across repeats, workdir untouched
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps
from studio.persistence.locks_v1 import MalformedAuthorityState, workdir_lock

MAX_DOC_BYTES = 20 * 1024
MAX_PACKET_BYTES = 64 * 1024


def packet_response_bytes(packet: Dict[str, Any]) -> bytes:
    """The exact bytes the review endpoint returns.

    Compact (canonical) JSON so the on-the-wire size equals what
    build_review_packet budgeted — pretty-printing would inflate the payload
    past the limit the packet was checked against."""
    return canonical_dumps(packet).encode("utf-8")

# Stable attention codes (customer/operator-safe).
AC_NONE = ""
AC_DOC_MISSING = "review_document_missing"
AC_DOC_OVERSIZED = "review_document_oversized"
AC_DOC_MALFORMED = "review_document_malformed"
AC_PACKET_OVERSIZED = "review_packet_oversized"
AC_AUTHORITY = "authority_attention_required"

# Documents a deliverable (PASS/ESCALATED) run must provide for review.
_REQUIRED_DOCS = ("scope", "client_reply_draft", "project_checklist")


def _agent_path(workdir: str, order_id: str, *parts: str) -> str:
    return os.path.join(workdir, "agent", str(order_id), *parts)


def _read_doc(path: str) -> Tuple[Optional[str], str]:
    """(plain_text, attention_code). Missing → (None, AC_DOC_MISSING)."""
    if not os.path.isfile(path):
        return None, AC_DOC_MISSING
    try:
        size = os.path.getsize(path)
    except OSError:
        return None, AC_DOC_MALFORMED
    if size > MAX_DOC_BYTES:
        return None, AC_DOC_OVERSIZED
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_DOC_BYTES + 1)
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None, AC_DOC_MALFORMED
    return text.replace("\r\n", "\n"), AC_NONE


def _read_json_doc(path: str) -> Tuple[Optional[Dict[str, Any]], str]:
    text, code = _read_doc(path)
    if text is None:
        return None, code
    try:
        obj = json.loads(text)
    except (ValueError, json.JSONDecodeError):
        return None, AC_DOC_MALFORMED
    if not isinstance(obj, dict):
        return None, AC_DOC_MALFORMED
    return obj, AC_NONE


def build_review_packet(base_workdir: str, owner_id: str, workdir: str, order_id: str) -> Dict[str, Any]:
    """Assemble the review packet for one order. Read-only.

    The ENTIRE assembly — queue/phase projection, latest run, artifact
    binding and every review document — runs under one workdir_lock, so the
    packet is a consistent snapshot: it can never mix the binding of one run
    with the documents of another. The workdir lock is reentrant, so the
    reviewed-approval path may build the packet inside its own critical
    section without deadlock.
    """
    with workdir_lock(workdir):
        return _build_review_packet_locked(base_workdir, owner_id, workdir, order_id)


def _build_review_packet_locked(base_workdir: str, owner_id: str, workdir: str, order_id: str) -> Dict[str, Any]:
    from studio.agents.artifact_binding_v1 import compute_artifact_binding
    from studio.operator.approval_queue_v1 import build_queue_item

    item = build_queue_item(base_workdir, owner_id, workdir, order_id)
    attention: List[str] = []
    if item.get("delivery_blocked_reason") == AC_AUTHORITY:
        attention.append(AC_AUTHORITY)

    try:
        binding = compute_artifact_binding(workdir, order_id)
    except MalformedAuthorityState:
        binding = {"run_id": "", "contract_sha256": "", "outputs_manifest_sha256": ""}
        attention.append(AC_AUTHORITY)

    docs: Dict[str, Optional[str]] = {}
    doc_codes: Dict[str, str] = {}
    for name, rel in (
        ("scope", ("outputs", "scope.md")),
        ("client_reply_draft", ("outputs", "client_reply_draft.md")),
        ("project_checklist", ("outputs", "project_checklist.md")),
    ):
        text, code = _read_doc(_agent_path(workdir, order_id, *rel))
        docs[name] = text
        doc_codes[name] = code

    missing_info, mi_code = _read_json_doc(_agent_path(workdir, order_id, "outputs", "missing_information.json"))
    escalation, esc_code = _read_json_doc(_agent_path(workdir, order_id, "outputs", "escalation_decision.json"))
    contract, contract_code = _read_json_doc(_agent_path(workdir, order_id, "agent_contract.json"))
    risk_report, risk_code = _read_json_doc(_agent_path(workdir, order_id, "risk_report.json"))

    verdict = str(item.get("verdict") or "")
    deliverable = verdict in ("AGENT_RUN_PASS", "AGENT_RUN_ESCALATED")

    # A deliverable run whose review documents are unreadable/oversized/missing
    # must not be approvable; sources that are legitimately absent on a
    # non-deliverable run (e.g. BLOCKED_INPUT has no scope draft) don't raise
    # attention — such runs aren't approvable anyway.
    if deliverable:
        for name in _REQUIRED_DOCS:
            if doc_codes[name] != AC_NONE:
                attention.append(doc_codes[name])
        for code in (mi_code, esc_code, contract_code):
            if code not in (AC_NONE, AC_DOC_MISSING):
                attention.append(code)
        if contract_code == AC_DOC_MISSING:
            attention.append(AC_DOC_MISSING)

    limitations: List[str] = []
    ai_mode = str(item.get("ai_mode") or "unknown")
    if isinstance(contract, dict):
        lim = contract.get("limitations")
        if isinstance(lim, list):
            limitations = [str(x) for x in lim if isinstance(x, str)][:20]

    risk_reasons: List[str] = []
    if isinstance(risk_report, dict):
        rc = risk_report.get("reason_codes")
        if isinstance(rc, list):
            risk_reasons = [str(x) for x in rc if isinstance(x, str)][:10]

    questions: List[str] = []
    missing_fields: List[str] = []
    ambiguous_fields: List[str] = []
    if isinstance(missing_info, dict):
        questions = [str(q) for q in (missing_info.get("questions") or []) if isinstance(q, str)][:30]
        missing_fields = [str(q) for q in (missing_info.get("missing_fields") or []) if isinstance(q, str)][:30]
        ambiguous_fields = [str(q) for q in (missing_info.get("ambiguous_fields") or []) if isinstance(q, str)][:30]

    escalations: List[str] = []
    escalation_decision = ""
    if isinstance(escalation, dict):
        escalations = [str(e) for e in (escalation.get("escalations") or []) if isinstance(e, str)][:10]
        escalation_decision = str(escalation.get("decision") or "")

    # Deterministic, order-stable attention list.
    seen = set()
    attention_codes = [c for c in attention if not (c in seen or seen.add(c))]

    approvable = bool(item.get("approvable")) and not attention_codes

    packet: Dict[str, Any] = {
        "status": "ok",
        "schema": "agent_operator_review_packet_v1",
        "owner_id": str(owner_id),
        "order_id": str(order_id),
        "agent_id": str(item.get("agent_id") or ""),
        "run_id": str(binding.get("run_id") or ""),
        "contract_sha256": str(binding.get("contract_sha256") or ""),
        "outputs_manifest_sha256": str(binding.get("outputs_manifest_sha256") or ""),
        "verdict": verdict,
        "risk": {"level": str(item.get("risk_level") or ""), "reasons": risk_reasons},
        "ai_mode": ai_mode,
        "documents": {
            "scope": docs["scope"] if doc_codes["scope"] == AC_NONE else None,
            "client_reply_draft": docs["client_reply_draft"] if doc_codes["client_reply_draft"] == AC_NONE else None,
            "project_checklist": docs["project_checklist"] if doc_codes["project_checklist"] == AC_NONE else None,
        },
        "document_codes": doc_codes,
        "missing_information": {
            "questions": questions,
            "missing_fields": missing_fields,
            "ambiguous_fields": ambiguous_fields,
        },
        "escalation": {"escalations": escalations, "decision": escalation_decision},
        "limitations": limitations,
        "approvable": approvable,
        "attention_codes": attention_codes,
    }

    # Total packet budget, enforced over the ACTUAL response bytes (the same
    # compact serialization the endpoint returns). Never silently trim a
    # document — fail closed by dropping ALL review content, keeping identity,
    # binding and a stable attention code, then re-verify the budget holds.
    if len(packet_response_bytes(packet)) > MAX_PACKET_BYTES:
        packet["documents"] = {"scope": None, "client_reply_draft": None, "project_checklist": None}
        packet["missing_information"] = {"questions": [], "missing_fields": [], "ambiguous_fields": []}
        packet["escalation"] = {"escalations": [], "decision": ""}
        packet["limitations"] = []
        packet["risk"] = {"level": str(item.get("risk_level") or ""), "reasons": []}
        packet["attention_codes"] = attention_codes + [AC_PACKET_OVERSIZED]
        packet["approvable"] = False
    return packet
