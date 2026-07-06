"""Workflow discovery V1 (AGENT_SERVICE_MVP).

Takes structured client intake data and produces a normalized discovery
document. Deterministic, rule-based, offline: no network, no LLM, no clock.

Reason codes are stable strings; no exception text ever reaches a customer.
"""

from __future__ import annotations

from typing import Any, Dict, List

DISCOVERY_SCHEMA_ID = "workflow_discovery_v1"

# Structured intake fields (all required unless listed optional).
REQUIRED_INTAKE_FIELDS = (
    "recurring_task",
    "frequency",
    "current_time_cost",
    "tools_and_sources",
    "required_inputs",
    "desired_output",
    "worst_failure",
    "human_approval_points",
    "success_definition",
    "failure_definition",
    "escalation_contact",
)

# Fields that are lists of strings; the rest are plain strings.
LIST_FIELDS = ("tools_and_sources", "required_inputs", "human_approval_points")

# Deterministic ambiguity rules (documented in the template runbook):
# a text field is ambiguous when it is shorter than MIN_CLEAR_LEN after
# normalization, or contains one of the AMBIGUOUS_MARKERS.
MIN_CLEAR_LEN = 12
AMBIGUOUS_MARKERS = (
    "not sure",
    "don't know",
    "dont know",
    "no idea",
    "anything",
    "everything",
    "whatever",
    "somehow",
    "maybe",
    "tbd",
    "???",
)
AMBIGUITY_CHECKED_FIELDS = ("recurring_task", "desired_output", "success_definition")

RC_INTAKE_NOT_OBJECT = "intake_not_object"
RC_MISSING_INPUT = "missing_input"           # emitted as missing_input:<field>
RC_INVALID_INPUT = "invalid_input"           # emitted as invalid_input:<field>
RC_AMBIGUOUS_SCOPE = "ambiguous_scope"       # emitted as ambiguous_scope:<field>


def _norm_str(v: Any) -> str:
    if not isinstance(v, str):
        return ""
    # Normalize whitespace + line endings deterministically.
    return " ".join(v.replace("\r\n", "\n").replace("\r", "\n").split())


def _norm_list(v: Any) -> List[str]:
    if isinstance(v, str):
        v = [p for p in (s.strip() for s in v.split(",")) if p]
    if not isinstance(v, list):
        return []
    out: List[str] = []
    for item in v:
        s = _norm_str(item)
        if s:
            out.append(s)
    return out


def _is_ambiguous(text: str) -> bool:
    low = text.lower()
    if len(low) < MIN_CLEAR_LEN:
        return True
    return any(m in low for m in AMBIGUOUS_MARKERS)


def normalize_discovery(intake: Any) -> Dict[str, Any]:
    """Normalize a structured intake payload.

    Returns:
      {
        "ok": bool,                    # True when all required inputs present & typed
        "discovery": {...} | None,     # normalized document (present when ok)
        "missing": [field, ...],       # missing/empty required fields
        "ambiguous": [field, ...],     # fields flagged by the ambiguity rules
        "reason_codes": [...],         # stable codes
      }

    Missing inputs are never invented; ambiguity does not fail normalization,
    it is surfaced so the runner can escalate `ambiguous_scope`.
    """
    if not isinstance(intake, dict):
        return {
            "ok": False,
            "discovery": None,
            "missing": list(REQUIRED_INTAKE_FIELDS),
            "ambiguous": [],
            "reason_codes": [RC_INTAKE_NOT_OBJECT],
        }

    codes: List[str] = []
    missing: List[str] = []
    doc: Dict[str, Any] = {"schema": DISCOVERY_SCHEMA_ID}

    for f in REQUIRED_INTAKE_FIELDS:
        raw = intake.get(f)
        if f in LIST_FIELDS:
            val_list = _norm_list(raw)
            if not val_list:
                missing.append(f)
            doc[f] = val_list
        else:
            val = _norm_str(raw)
            if not val:
                missing.append(f)
            doc[f] = val

    for k in sorted(set(intake.keys()) - set(REQUIRED_INTAKE_FIELDS)):
        codes.append(f"{RC_INVALID_INPUT}:{k}")

    for f in missing:
        codes.append(f"{RC_MISSING_INPUT}:{f}")

    ambiguous: List[str] = []
    if not missing:
        for f in AMBIGUITY_CHECKED_FIELDS:
            if _is_ambiguous(str(doc.get(f) or "")):
                ambiguous.append(f)
                codes.append(f"{RC_AMBIGUOUS_SCOPE}:{f}")

    ok = not missing and not any(c.startswith(RC_INVALID_INPUT) for c in codes)
    return {
        "ok": ok,
        "discovery": doc if ok else None,
        "missing": missing,
        "ambiguous": ambiguous,
        "reason_codes": codes,
    }


def missing_information_questions(missing: List[str]) -> List[str]:
    """Deterministic, customer-safe follow-up questions for missing fields."""
    questions = {
        "recurring_task": "Which recurring task should the agent handle?",
        "frequency": "How often does this task occur (daily, weekly, per request)?",
        "current_time_cost": "How much time does this task currently cost you?",
        "tools_and_sources": "Which tools and data sources are involved?",
        "required_inputs": "Which inputs must be available before the task can start?",
        "desired_output": "What exactly should the finished output look like?",
        "worst_failure": "What is the worst thing that could go wrong if the agent makes a mistake?",
        "human_approval_points": "At which points do you want a human to review or approve?",
        "success_definition": "How will you know a run was successful?",
        "failure_definition": "What counts as a failed run?",
        "escalation_contact": "Who should be contacted when the agent escalates?",
    }
    return [questions[f] for f in missing if f in questions]
