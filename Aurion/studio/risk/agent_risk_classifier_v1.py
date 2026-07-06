"""Agent risk classifier V1 (AGENT_SERVICE_MVP).

Rule-based, deterministic, offline. Classifies a normalized discovery document
into LOW / MEDIUM / HIGH and decides whether an action must be blocked.

Domain rules (product policy):
- finance / health / legal / money movement raise risk to HIGH
- deletion or irreversible writes raise risk to HIGH
- a fully_autonomous request is ALWAYS blocked (policy_blocked), at every
  risk level: the Client Intake Agent V1 is a human-reviewed product and the
  whole delivery promise includes recorded human approval. The
  `fully_autonomous` enum value stays in the contract schema so the request
  can be recognised and explicitly refused (and for forward compatibility);
  it is never accepted in V1.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

RISK_SCHEMA_ID = "agent_risk_report_v1"

# Keyword rules are matched on lowercase text of the joined discovery fields.
# (category, reason_code, keywords)
HIGH_RISK_RULES: Tuple[Tuple[str, str, Tuple[str, ...]], ...] = (
    ("finance", "risk_finance", (
        "invoice", "invoicing", "payment", "payout", "bank", "banking", "iban",
        "money", "wire transfer", "refund", "payroll", "accounting", "tax",
        "crypto", "wallet",
    )),
    ("health", "risk_health", (
        "health", "medical", "patient", "diagnosis", "prescription", "clinic",
        "therapy", "medication",
    )),
    ("legal", "risk_legal", (
        "legal advice", "contract signing", "lawsuit", "court", "gdpr request",
        "legal claim", "attorney", "lawyer",
    )),
    ("money_movement", "risk_money_movement", (
        "send money", "transfer funds", "charge card", "charge the card",
        "execute payment", "pay out", "issue refund",
    )),
    ("irreversible", "risk_irreversible_action", (
        "delete", "deletion", "drop table", "purge", "erase", "remove records",
        "irreversible", "overwrite production", "mass email", "bulk send",
    )),
)

# Fields scanned for risk keywords.
SCANNED_FIELDS = (
    "recurring_task",
    "tools_and_sources",
    "required_inputs",
    "desired_output",
    "worst_failure",
)

RC_POLICY_BLOCKED = "policy_blocked"


def _joined_text(discovery: Dict[str, Any]) -> str:
    parts: List[str] = []
    for f in SCANNED_FIELDS:
        v = discovery.get(f)
        if isinstance(v, list):
            parts.extend(str(x) for x in v)
        elif isinstance(v, str):
            parts.append(v)
    return " \n ".join(parts).lower()


def classify_agent_risk(
    discovery: Dict[str, Any],
    *,
    base_risk: str = "MEDIUM",
    requested_mode: str = "human_review_required",
) -> Dict[str, Any]:
    """Classify risk for a discovery document.

    Returns a deterministic risk report:
      {
        "schema": "agent_risk_report_v1",
        "risk_level": "LOW"|"MEDIUM"|"HIGH",
        "base_risk": ...,
        "matched_categories": [...],
        "reason_codes": [...],
        "blocked": bool,               # action must not proceed as requested
        "blocked_reason_codes": [...],
        "requested_mode": ...,
      }
    """
    text = _joined_text(discovery if isinstance(discovery, dict) else {})

    matched: List[str] = []
    codes: List[str] = []
    for category, code, keywords in HIGH_RISK_RULES:
        if any(k in text for k in keywords):
            matched.append(category)
            codes.append(code)

    order = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
    base = base_risk if base_risk in order else "MEDIUM"
    risk = "HIGH" if matched else base

    blocked = False
    blocked_codes: List[str] = []
    # PILOT_FIX_1: autonomous operation is refused regardless of risk level —
    # V1 is a human-reviewed product, full stop.
    if requested_mode == "fully_autonomous":
        blocked = True
        blocked_codes.append(RC_POLICY_BLOCKED)

    return {
        "schema": RISK_SCHEMA_ID,
        "risk_level": risk,
        "base_risk": base,
        "matched_categories": matched,
        "reason_codes": codes,
        "blocked": blocked,
        "blocked_reason_codes": blocked_codes,
        "requested_mode": str(requested_mode),
    }
