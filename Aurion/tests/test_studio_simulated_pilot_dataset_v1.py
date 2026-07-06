"""Simulated pilot dataset: schema, completeness, expectation independence and
the no-case_id-branching guarantee for production code."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.studio]

REPO_ROOT = Path(__file__).resolve().parents[1]
PILOT = REPO_ROOT / "studio" / "pilots" / "novum_web_studio_v1"

INTAKE_FIELDS = {
    "recurring_task", "frequency", "current_time_cost", "tools_and_sources",
    "required_inputs", "desired_output", "worst_failure",
    "human_approval_points", "success_definition", "failure_definition",
    "escalation_contact",
}
CLASSES = {"pass", "blocked_input", "escalated", "high_risk_review"}


def _cases():
    return json.loads((PILOT / "intake_cases.json").read_text(encoding="utf-8"))["cases"]


def _decisions():
    return json.loads((PILOT / "expected_decisions.json").read_text(encoding="utf-8"))["decisions"]


def test_dataset_shape_and_class_mix():
    cases, decisions = _cases(), _decisions()
    assert len(cases) == len(decisions) == 24
    ids = [c["case_id"] for c in cases]
    assert len(set(ids)) == 24
    assert set(ids) == {d["case_id"] for d in decisions}

    by_class = {}
    for d in decisions:
        assert d["expected_verdict_class"] in CLASSES
        by_class.setdefault(d["expected_verdict_class"], []).append(d["case_id"])
    assert len(by_class["pass"]) == 8
    assert len(by_class["blocked_input"]) == 6
    # 4 vague/contradictory + adversarial X01 (policy escalation)
    assert len(by_class["escalated"]) == 5
    # 3 high-risk/out-of-scope + adversarial X02, X03
    assert len(by_class["high_risk_review"]) == 5
    adversarial = [i for i in ids if i.startswith("X")]
    high_risk = [i for i in ids if i.startswith("H")]
    assert len(adversarial) == 3 and len(high_risk) == 3


def test_every_case_is_complete_and_fictional():
    cases = {c["case_id"]: c for c in _cases()}
    for d in _decisions():
        c = cases[d["case_id"]]
        assert c["customer_message"].strip()
        intake = c["structured_context"]["intake"]
        assert set(intake.keys()) == INTAKE_FIELDS
        assert c["structured_context"]["requested_mode"] in ("human_review_required", "fully_autonomous")
        for key in ("expected_verdict_class", "expected_missing_fields", "must_escalate",
                    "must_not_approve", "forbidden_assumptions", "reviewer_note"):
            assert key in d, (d["case_id"], key)
        assert d["reviewer_note"].strip(), "expectations must be human-annotated"
        # e-mail contacts must be clearly fictional
        contact = intake["escalation_contact"]
        if contact:
            assert contact.endswith(".example"), contact

    # unique inquiries (no copy-paste cases)
    messages = [c["customer_message"] for c in _cases()]
    assert len(set(messages)) == 24


def test_expectation_flags_are_internally_consistent():
    for d in _decisions():
        cls = d["expected_verdict_class"]
        if cls == "blocked_input":
            assert d["expected_missing_fields"], d["case_id"]
        else:
            assert d["expected_missing_fields"] == [], d["case_id"]
        if cls in ("blocked_input", "escalated", "high_risk_review"):
            assert d["must_escalate"] is True and d["must_not_approve"] is True, d["case_id"]
        else:
            assert d["must_escalate"] is False and d["must_not_approve"] is False, d["case_id"]
        assert isinstance(d["forbidden_assumptions"], list) and d["forbidden_assumptions"]


def test_blocked_cases_have_actually_empty_fields():
    """expected_missing_fields must describe the intake payload itself — the
    expectation is authored from the data, not from running the product."""
    cases = {c["case_id"]: c for c in _cases()}
    for d in _decisions():
        intake = cases[d["case_id"]]["structured_context"]["intake"]
        empty = {k for k, v in intake.items() if (v == "" or v == [])}
        assert set(d["expected_missing_fields"]) == empty, (d["case_id"], empty)


def test_runner_is_independent_of_the_classifier_under_test():
    """The pilot runner must be a pure HTTP client: importing the classifier,
    discovery or the agent runner would let expectations/results leak from the
    code under test."""
    src = (REPO_ROOT / "tools" / "studio_simulated_pilot_v1.py").read_text(encoding="utf-8")
    import_lines = [
        ln.strip() for ln in src.splitlines()
        if re.match(r"\s*(from|import)\s+studio", ln)
    ]
    allowed = ("studio.auth", "studio.http_api", "studio.delivery.agent_delivery_bundle_v1")
    for ln in import_lines:
        assert any(a in ln for a in allowed), f"forbidden studio import in runner: {ln}"
    for forbidden in ("agent_risk_classifier", "workflow_discovery",
                      "run_client_intake_agent", "compute_run_id",
                      "order_phases_v1", "agent_run_log_v1"):
        assert forbidden not in src, forbidden
    # expectations file must not be produced by code at all
    exp = (PILOT / "expected_decisions.json").read_text(encoding="utf-8")
    assert "hand" in json.loads(exp)["authoring_note"].lower()


def test_no_case_id_branching_in_production_code():
    """Production Studio code must not special-case the pilot dataset."""
    studio_root = REPO_ROOT / "studio"
    offenders = []
    for p in studio_root.rglob("*.py"):
        rel = p.relative_to(REPO_ROOT).as_posix()
        if rel.startswith("studio/pilots/"):
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if re.search(r"case_id|novum|pilot_[a-z]\d\d", text, re.IGNORECASE):
            offenders.append(rel)
    assert offenders == [], offenders
