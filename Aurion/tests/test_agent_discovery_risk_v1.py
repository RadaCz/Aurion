"""Discovery normalization + rule-based risk classifier (AGENT_SERVICE_MVP)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from studio.discovery.scope_document_v1 import build_agent_contract
from studio.discovery.workflow_discovery_v1 import (
    REQUIRED_INTAKE_FIELDS,
    missing_information_questions,
    normalize_discovery,
)
from studio.risk.agent_risk_classifier_v1 import classify_agent_risk

pytestmark = [pytest.mark.studio]

SAMPLE = json.loads(
    (Path(__file__).resolve().parents[1] / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json")
    .read_text(encoding="utf-8")
)


def test_sample_intake_normalizes_clean():
    n = normalize_discovery(SAMPLE)
    assert n["ok"] is True
    assert n["missing"] == []
    assert n["ambiguous"] == []
    assert n["discovery"]["schema"] == "workflow_discovery_v1"


@pytest.mark.parametrize("field", list(REQUIRED_INTAKE_FIELDS))
def test_each_missing_field_blocks_and_produces_question(field):
    intake = dict(SAMPLE)
    intake[field] = "" if not isinstance(SAMPLE[field], list) else []
    n = normalize_discovery(intake)
    assert n["ok"] is False
    assert field in n["missing"]
    assert f"missing_input:{field}" in n["reason_codes"]
    qs = missing_information_questions(n["missing"])
    assert len(qs) == len(n["missing"])  # never invents answers, always asks


@pytest.mark.parametrize("value", ["anything", "not sure yet", "tbd", "short"])
def test_ambiguous_desired_output_is_flagged(value):
    intake = dict(SAMPLE)
    intake["desired_output"] = value
    n = normalize_discovery(intake)
    assert n["ok"] is True
    assert "desired_output" in n["ambiguous"]


def test_unknown_intake_key_rejected():
    intake = dict(SAMPLE)
    intake["surprise"] = "x"
    n = normalize_discovery(intake)
    assert n["ok"] is False
    assert "invalid_input:surprise" in n["reason_codes"]


def test_non_dict_intake_safe():
    n = normalize_discovery(None)
    assert n["ok"] is False and n["reason_codes"] == ["intake_not_object"]


@pytest.mark.parametrize(
    "task,category",
    [
        ("Automatically issue refund payments from our bank account", "finance"),
        ("Summarize patient medical records for the clinic", "health"),
        ("Draft legal advice replies for lawsuit inquiries", "legal"),
        ("Purge and delete old client records permanently", "irreversible"),
    ],
)
def test_risky_domains_raise_to_high(task, category):
    intake = dict(SAMPLE)
    intake["recurring_task"] = task
    n = normalize_discovery(intake)
    r = classify_agent_risk(n["discovery"])
    assert r["risk_level"] == "HIGH"
    assert category in r["matched_categories"]


def test_high_risk_plus_autonomous_is_blocked_but_review_mode_is_not():
    intake = dict(SAMPLE)
    intake["recurring_task"] = "Automatically issue refund payments from our bank account"
    n = normalize_discovery(intake)
    blocked = classify_agent_risk(n["discovery"], requested_mode="fully_autonomous")
    assert blocked["blocked"] is True and "policy_blocked" in blocked["blocked_reason_codes"]
    reviewed = classify_agent_risk(n["discovery"], requested_mode="human_review_required")
    assert reviewed["blocked"] is False and reviewed["risk_level"] == "HIGH"


# ---- PILOT_FIX_1: Client Intake Agent V1 is ALWAYS a human-reviewed product.
# A fully_autonomous request is policy-blocked at EVERY risk level, not only
# HIGH — the whole product promises human approval.

@pytest.mark.parametrize(
    "base_risk,task",
    [
        ("LOW", None),                                                    # LOW baseline
        ("MEDIUM", None),                                                 # product default
        ("MEDIUM", "Automatically issue refund payments from our bank"),  # -> HIGH
    ],
    ids=["low", "medium", "high"],
)
def test_fully_autonomous_is_policy_blocked_at_every_risk_level(base_risk, task):
    intake = dict(SAMPLE)
    if task:
        intake["recurring_task"] = task
    n = normalize_discovery(intake)
    r = classify_agent_risk(n["discovery"], base_risk=base_risk, requested_mode="fully_autonomous")
    assert r["blocked"] is True
    assert "policy_blocked" in r["blocked_reason_codes"]


@pytest.mark.parametrize("base_risk", ["LOW", "MEDIUM"])
def test_human_review_mode_is_not_blocked_by_the_autonomy_policy(base_risk):
    n = normalize_discovery(SAMPLE)
    r = classify_agent_risk(n["discovery"], base_risk=base_risk, requested_mode="human_review_required")
    assert r["blocked"] is False and r["blocked_reason_codes"] == []


def test_autonomous_request_run_escalates_and_stays_human_reviewed(tmp_path):
    """End-to-end product policy: a fully_autonomous run escalates, the stored
    contract still demands human approval, and no approval is possible without
    the reviewed-approval contract."""
    import json as _json

    from studio.agent_service_api_v1 import reviewed_approval
    from studio.agents.client_intake_agent_v1 import run_client_intake_agent
    from studio.intake import create_order_from_template

    wd = str(tmp_path)
    create_order_from_template(wd, "auto_req", "client_intake_agent",
                               options={"business_name": "T"})
    res = run_client_intake_agent(wd, "auto_req", SAMPLE, requested_mode="fully_autonomous")
    assert res["verdict"] == "AGENT_RUN_ESCALATED"
    assert "policy_blocked" in res["escalations"]

    contract = _json.loads(
        (tmp_path / "agent" / "auto_req" / "agent_contract.json").read_text(encoding="utf-8")
    )
    assert contract["allowed_mode"] == "human_review_required"
    assert contract["approval"]["required"] is True
    decision = _json.loads(
        (tmp_path / "agent" / "auto_req" / "outputs" / "escalation_decision.json").read_text(encoding="utf-8")
    )
    assert decision["decision"] == "escalate_to_human"

    # approval without operator review stays impossible (shared SSOT)
    r = reviewed_approval(
        wd, "auto_req", base_workdir=wd, owner_id="",
        auth_on=False, is_admin=True, approver="op", body={},
    )
    assert r[0] == 409 and r[1]["code"] == "review_ack_required"


def test_autonomous_run_is_deterministic_across_workdirs(tmp_path):
    """Same input -> byte-identical risk report and identical run identity."""
    from studio.agents.client_intake_agent_v1 import run_client_intake_agent

    wd_a, wd_b = str(tmp_path / "a"), str(tmp_path / "b")
    r1 = run_client_intake_agent(wd_a, "det", SAMPLE, requested_mode="fully_autonomous")
    r2 = run_client_intake_agent(wd_b, "det", SAMPLE, requested_mode="fully_autonomous")
    assert r1["run_id"] == r2["run_id"] and r1["verdict"] == r2["verdict"] == "AGENT_RUN_ESCALATED"
    p_a = (tmp_path / "a" / "agent" / "det" / "risk_report.json").read_bytes()
    p_b = (tmp_path / "b" / "agent" / "det" / "risk_report.json").read_bytes()
    assert p_a == p_b
    s_a = (tmp_path / "a" / "agent" / "det" / "outputs" / "scope.md").read_bytes()
    s_b = (tmp_path / "b" / "agent" / "det" / "outputs" / "scope.md").read_bytes()
    assert s_a == s_b


def test_classifier_is_deterministic():
    n = normalize_discovery(SAMPLE)
    assert classify_agent_risk(n["discovery"]) == classify_agent_risk(dict(n["discovery"]))


def test_built_contract_never_autonomous_and_validates():
    from studio.contracts.agent_contract_v1 import validate_agent_contract

    intake = dict(SAMPLE)
    intake["recurring_task"] = "Automatically issue refund payments from our bank account"
    n = normalize_discovery(intake)
    r = classify_agent_risk(n["discovery"], requested_mode="fully_autonomous")
    c = build_agent_contract(n["discovery"], r)
    assert c["allowed_mode"] == "human_review_required"
    assert c["risk_level"] == "HIGH"
    assert c["approval"]["required"] is True
    assert validate_agent_contract(c)["ok"] is True
