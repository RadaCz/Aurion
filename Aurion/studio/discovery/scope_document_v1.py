"""Scope document V1 (AGENT_SERVICE_MVP).

Renders deterministic, customer-facing artifacts from a normalized discovery
document + risk report:

- scope.md            (scope draft)
- project checklist   (markdown)
- client reply draft  (markdown; NEVER sent automatically)
- agent_contract.json (instance for client_intake_agent_v1)

No network, no LLM, no clock. Missing data is surfaced, never invented.
"""

from __future__ import annotations

from typing import Any, Dict, List

from studio.contracts.agent_contract_v1 import (
    ESCALATION_CONDITIONS,
    SCHEMA_ID,
)

AGENT_ID = "client_intake_agent_v1"


def _lines_block(items: List[str]) -> str:
    return "\n".join(f"- {x}" for x in items) if items else "- (none provided)"


def build_scope_markdown(discovery: Dict[str, Any], risk: Dict[str, Any]) -> str:
    """Deterministic scope.md draft. Marked as DRAFT pending human approval."""
    return (
        "# Scope Draft — Client Intake Agent\n"
        "\n"
        "> STATUS: DRAFT — requires human review and approval before it is binding.\n"
        "\n"
        "## Recurring task\n"
        f"{discovery.get('recurring_task', '')}\n"
        "\n"
        "## Cadence and cost\n"
        f"- Frequency: {discovery.get('frequency', '')}\n"
        f"- Current time cost: {discovery.get('current_time_cost', '')}\n"
        "\n"
        "## Tools and sources\n"
        f"{_lines_block(list(discovery.get('tools_and_sources') or []))}\n"
        "\n"
        "## Required inputs\n"
        f"{_lines_block(list(discovery.get('required_inputs') or []))}\n"
        "\n"
        "## Desired output\n"
        f"{discovery.get('desired_output', '')}\n"
        "\n"
        "## Human approval points\n"
        f"{_lines_block(list(discovery.get('human_approval_points') or []))}\n"
        "\n"
        "## Success / failure\n"
        f"- Success: {discovery.get('success_definition', '')}\n"
        f"- Failure: {discovery.get('failure_definition', '')}\n"
        f"- Worst failure: {discovery.get('worst_failure', '')}\n"
        "\n"
        "## Risk\n"
        f"- Risk level: {risk.get('risk_level', '')}\n"
        f"- Matched risk categories: {', '.join(risk.get('matched_categories') or []) or '(none)'}\n"
        "\n"
        "## Escalation\n"
        f"- Contact: {discovery.get('escalation_contact', '')}\n"
        f"- Conditions: {', '.join(ESCALATION_CONDITIONS)}\n"
        "\n"
        "## Out of scope\n"
        "- Sending anything automatically (email, messages, posts).\n"
        "- Legal or financial decisions.\n"
        "- Changing data in external systems.\n"
    )


def build_project_checklist(discovery: Dict[str, Any]) -> str:
    """Deterministic project checklist markdown."""
    items = [
        "Confirm scope draft with the client",
        "Confirm required inputs are available: "
        + (", ".join(list(discovery.get("required_inputs") or [])) or "(list pending)"),
        "Confirm tools/sources access: "
        + (", ".join(list(discovery.get("tools_and_sources") or [])) or "(list pending)"),
        "Agree on human approval points",
        "Agree on escalation contact and response window",
        "Run sample intake end-to-end (deterministic path)",
        "Review run log and outputs with the client",
        "Record human approval before delivery",
    ]
    return "# Project Checklist — Client Intake Agent\n\n" + "\n".join(
        f"- [ ] {x}" for x in items
    ) + "\n"


def build_client_reply_draft(discovery: Dict[str, Any], missing_questions: List[str]) -> str:
    """Draft reply for the operator to review and send manually.

    This draft is NEVER sent automatically and never claims human approval
    that has not happened.
    """
    missing_block = (
        "\n".join(f"- {q}" for q in missing_questions)
        if missing_questions
        else "- (no open questions — please confirm the scope draft)"
    )
    return (
        "# Client Reply Draft (for human review — not sent automatically)\n"
        "\n"
        "Hello,\n"
        "\n"
        "thank you for the intake. Based on what you sent, here is our understanding:\n"
        "\n"
        f"- Task: {discovery.get('recurring_task', '')}\n"
        f"- Frequency: {discovery.get('frequency', '')}\n"
        f"- Desired output: {discovery.get('desired_output', '')}\n"
        "\n"
        "Open questions before we can finalize the scope:\n"
        f"{missing_block}\n"
        "\n"
        "Nothing is executed automatically: every delivery includes a human "
        "review and approval step on our side.\n"
        "\n"
        "Best regards,\n"
        "Aurion Studio\n"
    )


def build_agent_contract(discovery: Dict[str, Any], risk: Dict[str, Any]) -> Dict[str, Any]:
    """Build the concrete agent contract instance for this client.

    risk_level is the classifier result (never lower than MEDIUM for this
    product). Mode is always human_review_required in AGENT_SERVICE_MVP.
    """
    risk_level = str(risk.get("risk_level") or "MEDIUM")
    if risk_level not in ("MEDIUM", "HIGH"):
        risk_level = "MEDIUM"
    return {
        "schema": SCHEMA_ID,
        "agent_id": AGENT_ID,
        "version": 1,
        "title": "Client Intake Agent",
        "niche": "client intake for small service businesses",
        "workflow": "client_intake",
        "risk_level": risk_level,
        "allowed_mode": "human_review_required",
        "trigger": "manual",
        "inputs": [f"intake.{f}" for f in sorted(discovery.keys()) if f != "schema"],
        "steps": [
            "normalize_intake",
            "classify_risk",
            "draft_scope",
            "list_missing_information",
            "draft_project_checklist",
            "draft_client_reply",
            "decide_escalation",
            "await_human_approval",
        ],
        "outputs": [
            "scope.md",
            "missing_information.json",
            "project_checklist.md",
            "client_reply_draft.md",
            "escalation_decision.json",
            "approval_state.json",
        ],
        "escalation": {
            "conditions": list(ESCALATION_CONDITIONS),
            "contact": str(discovery.get("escalation_contact") or ""),
        },
        "limitations": [
            "Never sends email or messages automatically.",
            "Never makes legal or financial decisions.",
            "Never invents missing client data.",
            "Never writes to external systems.",
            "Output is a draft until a human approves it.",
        ],
        "monitoring": {
            "run_log": ".aurion/logs/agent_runs.jsonl",
            "summary": "every run appends an auditable record; verdicts: PASS/ESCALATED/FAILED/BLOCKED_INPUT",
        },
        "approval": {
            "required": True,
            "approver_role": "studio_operator",
        },
        "ai_mode": {
            "mode": "deterministic_local",
            "provider": "",
            "requires_api_key": False,
        },
    }
