"""Agent Contract V1 — single source of truth (AGENT_SERVICE_MVP).

The Python constants + validator in this module are the SSOT. The JSON Schema
file `studio/schemas/agent_contract_v1.json` is RENDERED from `render_schema()`
and must be byte-identical to it (enforced by tests + the agent service gate),
so schema and validator cannot drift.

Hard rules:
- deterministic, no timestamps, no randomness, no network
- validation returns stable reason codes, never exception text
- canonical JSON via aurion_core.canonical_json (the only approved byte-truth)
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps

SCHEMA_ID = "agent_contract_v1"

RISK_LEVELS: Tuple[str, ...] = ("LOW", "MEDIUM", "HIGH")

# Operating modes. `fully_autonomous` exists in the enum so the validator can
# explicitly REJECT it for HIGH risk (and require approval for MEDIUM/HIGH).
ALLOWED_MODES: Tuple[str, ...] = (
    "human_review_required",
    "human_in_the_loop",
    "fully_autonomous",
)

TRIGGERS: Tuple[str, ...] = ("manual", "scheduled", "event")

AI_MODES: Tuple[str, ...] = ("deterministic_local", "optional_ai_adapter")

ESCALATION_CONDITIONS: Tuple[str, ...] = (
    "missing_input",
    "low_confidence",
    "ambiguous_scope",
    "policy_blocked",
    "external_api_failure",
    "human_approval_required",
)

REQUIRED_FIELDS: Tuple[str, ...] = (
    "schema",
    "agent_id",
    "version",
    "title",
    "niche",
    "workflow",
    "risk_level",
    "allowed_mode",
    "trigger",
    "inputs",
    "steps",
    "outputs",
    "escalation",
    "limitations",
    "monitoring",
    "approval",
    "ai_mode",
)

# Reason codes (stable, customer-safe, never carry exception text).
RC_NOT_OBJECT = "contract_not_object"
RC_MISSING = "missing_field"          # emitted as missing_field:<name>
RC_UNKNOWN = "unknown_field"          # emitted as unknown_field:<name>
RC_INVALID = "invalid_field"          # emitted as invalid_field:<name>
RC_SCHEMA_MISMATCH = "schema_mismatch"
RC_HIGH_RISK_AUTONOMY = "high_risk_autonomy_forbidden"
RC_APPROVAL_REQUIRED = "human_approval_required_for_risk"
RC_ESCALATION_EMPTY = "escalation_conditions_required"
RC_ESCALATION_UNKNOWN = "escalation_condition_unknown"
RC_LIMITATIONS_EMPTY = "limitation_required"


def _is_nonempty_str(v: Any) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _is_str_list(v: Any) -> bool:
    return isinstance(v, list) and bool(v) and all(_is_nonempty_str(x) for x in v)


def validate_agent_contract(obj: Any) -> Dict[str, Any]:
    """Validate an agent contract. Returns {"ok": bool, "reason_codes": [...]}.

    Never raises for bad input; reason codes are stable strings.
    """
    codes: List[str] = []

    if not isinstance(obj, dict):
        return {"ok": False, "reason_codes": [RC_NOT_OBJECT]}

    keys = set(obj.keys())
    for f in REQUIRED_FIELDS:
        if f not in keys:
            codes.append(f"{RC_MISSING}:{f}")
    for k in sorted(keys - set(REQUIRED_FIELDS)):
        codes.append(f"{RC_UNKNOWN}:{k}")

    if "schema" in obj and obj.get("schema") != SCHEMA_ID:
        codes.append(RC_SCHEMA_MISMATCH)

    for f in ("agent_id", "title", "niche", "workflow"):
        if f in obj and not _is_nonempty_str(obj.get(f)):
            codes.append(f"{RC_INVALID}:{f}")

    version = obj.get("version")
    if "version" in obj and (not isinstance(version, int) or version < 1):
        codes.append(f"{RC_INVALID}:version")

    risk = obj.get("risk_level")
    if "risk_level" in obj and risk not in RISK_LEVELS:
        codes.append(f"{RC_INVALID}:risk_level")

    mode = obj.get("allowed_mode")
    if "allowed_mode" in obj and mode not in ALLOWED_MODES:
        codes.append(f"{RC_INVALID}:allowed_mode")

    if "trigger" in obj and obj.get("trigger") not in TRIGGERS:
        codes.append(f"{RC_INVALID}:trigger")

    for f in ("inputs", "steps", "outputs"):
        if f in obj and not _is_str_list(obj.get(f)):
            codes.append(f"{RC_INVALID}:{f}")

    # escalation: {"conditions": [...], "contact": "..."}
    esc = obj.get("escalation")
    if "escalation" in obj:
        if not isinstance(esc, dict) or not _is_nonempty_str(esc.get("contact")):
            codes.append(f"{RC_INVALID}:escalation")
        else:
            conds = esc.get("conditions")
            if not isinstance(conds, list) or not conds:
                codes.append(RC_ESCALATION_EMPTY)
            else:
                for c in conds:
                    if c not in ESCALATION_CONDITIONS:
                        codes.append(RC_ESCALATION_UNKNOWN)
                        break

    lim = obj.get("limitations")
    if "limitations" in obj and not _is_str_list(lim):
        codes.append(RC_LIMITATIONS_EMPTY)

    mon = obj.get("monitoring")
    if "monitoring" in obj:
        if not isinstance(mon, dict) or not _is_nonempty_str(mon.get("run_log")):
            codes.append(f"{RC_INVALID}:monitoring")

    appr = obj.get("approval")
    approval_required = None
    if "approval" in obj:
        if not isinstance(appr, dict) or not isinstance(appr.get("required"), bool):
            codes.append(f"{RC_INVALID}:approval")
        else:
            approval_required = bool(appr.get("required"))

    aim = obj.get("ai_mode")
    if "ai_mode" in obj:
        if not isinstance(aim, dict) or aim.get("mode") not in AI_MODES:
            codes.append(f"{RC_INVALID}:ai_mode")

    # Policy rules (only meaningful when base fields parse).
    if risk in RISK_LEVELS and mode in ALLOWED_MODES:
        if risk == "HIGH" and mode == "fully_autonomous":
            codes.append(RC_HIGH_RISK_AUTONOMY)
        if risk in ("MEDIUM", "HIGH") and approval_required is not True:
            codes.append(RC_APPROVAL_REQUIRED)

    # Deterministic, de-duplicated, order-stable codes.
    seen = set()
    out: List[str] = []
    for c in codes:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return {"ok": not out, "reason_codes": out}


def canonical_contract_json(obj: Dict[str, Any]) -> str:
    """Canonical, deterministic JSON string for hashing/storage (LF, no trailing ws)."""
    return canonical_dumps(obj) + "\n"


def render_schema() -> Dict[str, Any]:
    """Render the JSON Schema from the SSOT constants above."""
    str_list = {"type": "array", "minItems": 1, "items": {"type": "string", "minLength": 1}}
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "$id": "https://aurion.studio/schemas/agent_contract_v1.json",
        "title": "Aurion Studio Agent Contract V1",
        "description": (
            "Rendered from studio/contracts/agent_contract_v1.py (SSOT). "
            "Do not edit by hand; regenerate via render_schema()."
        ),
        "type": "object",
        "additionalProperties": False,
        "required": list(REQUIRED_FIELDS),
        "properties": {
            "schema": {"const": SCHEMA_ID},
            "agent_id": {"type": "string", "minLength": 1},
            "version": {"type": "integer", "minimum": 1},
            "title": {"type": "string", "minLength": 1},
            "niche": {"type": "string", "minLength": 1},
            "workflow": {"type": "string", "minLength": 1},
            "risk_level": {"enum": list(RISK_LEVELS)},
            "allowed_mode": {"enum": list(ALLOWED_MODES)},
            "trigger": {"enum": list(TRIGGERS)},
            "inputs": str_list,
            "steps": str_list,
            "outputs": str_list,
            "escalation": {
                "type": "object",
                "additionalProperties": False,
                "required": ["conditions", "contact"],
                "properties": {
                    "conditions": {
                        "type": "array",
                        "minItems": 1,
                        "items": {"enum": list(ESCALATION_CONDITIONS)},
                    },
                    "contact": {"type": "string", "minLength": 1},
                },
            },
            "limitations": str_list,
            "monitoring": {
                "type": "object",
                "additionalProperties": False,
                "required": ["run_log"],
                "properties": {
                    "run_log": {"type": "string", "minLength": 1},
                    "summary": {"type": "string"},
                },
            },
            "approval": {
                "type": "object",
                "additionalProperties": False,
                "required": ["required"],
                "properties": {
                    "required": {"type": "boolean"},
                    "approver_role": {"type": "string"},
                },
            },
            "ai_mode": {
                "type": "object",
                "additionalProperties": False,
                "required": ["mode"],
                "properties": {
                    "mode": {"enum": list(AI_MODES)},
                    "provider": {"type": "string"},
                    "requires_api_key": {"type": "boolean"},
                },
            },
        },
        "x-policy": {
            "high_risk_autonomy_forbidden": "risk_level=HIGH must not use allowed_mode=fully_autonomous",
            "human_approval_required_for_risk": "risk_level in (MEDIUM, HIGH) requires approval.required=true",
        },
    }


def rendered_schema_json() -> str:
    """Canonical bytes for studio/schemas/agent_contract_v1.json."""
    return canonical_contract_json(render_schema())
