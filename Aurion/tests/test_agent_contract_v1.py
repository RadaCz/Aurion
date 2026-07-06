"""Agent Contract V1 — SSOT validator + schema no-drift (AGENT_SERVICE_MVP)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from studio.contracts.agent_contract_v1 import (
    canonical_contract_json,
    rendered_schema_json,
    validate_agent_contract,
)

pytestmark = [pytest.mark.studio]

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_CONTRACT = REPO_ROOT / "studio" / "templates" / "client_intake_agent_v1" / "agent_contract.json"
SCHEMA_FILE = REPO_ROOT / "studio" / "schemas" / "agent_contract_v1.json"


def _valid_contract() -> dict:
    return json.loads(TEMPLATE_CONTRACT.read_text(encoding="utf-8"))


def test_template_contract_is_valid():
    v = validate_agent_contract(_valid_contract())
    assert v == {"ok": True, "reason_codes": []}


def test_schema_file_matches_ssot_render():
    # studio/schemas/agent_contract_v1.json is generated from the Python SSOT;
    # any drift is a hard failure.
    assert SCHEMA_FILE.read_text(encoding="utf-8") == rendered_schema_json()


@pytest.mark.parametrize(
    "mutate,expected_code",
    [
        (lambda c: c.pop("agent_id"), "missing_field:agent_id"),
        (lambda c: c.pop("limitations"), "missing_field:limitations"),
        (lambda c: c.update(extra_key=1), "unknown_field:extra_key"),
        (lambda c: c.update(schema="other"), "schema_mismatch"),
        (lambda c: c.update(risk_level="EXTREME"), "invalid_field:risk_level"),
        (lambda c: c.update(allowed_mode="yolo"), "invalid_field:allowed_mode"),
        (lambda c: c.update(trigger="webhook2"), "invalid_field:trigger"),
        (lambda c: c.update(version=0), "invalid_field:version"),
        (lambda c: c.update(inputs=[]), "invalid_field:inputs"),
        (lambda c: c.update(limitations=[]), "limitation_required"),
        (lambda c: c["escalation"].update(conditions=[]), "escalation_conditions_required"),
        (lambda c: c["escalation"].update(conditions=["nonsense"]), "escalation_condition_unknown"),
        (lambda c: c.update(risk_level="HIGH", allowed_mode="fully_autonomous"), "high_risk_autonomy_forbidden"),
        (lambda c: c["approval"].update(required=False), "human_approval_required_for_risk"),
    ],
)
def test_validator_rejects_with_stable_reason_codes(mutate, expected_code):
    c = _valid_contract()
    mutate(c)
    v = validate_agent_contract(c)
    assert v["ok"] is False
    assert expected_code in v["reason_codes"], v["reason_codes"]
    # Reason codes never contain exception text.
    assert all("Error" not in rc and "(" not in rc for rc in v["reason_codes"])


def test_validator_never_raises_on_garbage():
    for garbage in (None, 42, "x", [], {"schema": object() if False else 1}):
        v = validate_agent_contract(garbage if not isinstance(garbage, dict) else garbage)
        assert v["ok"] is False


def test_canonical_json_is_deterministic():
    c = _valid_contract()
    assert canonical_contract_json(c) == canonical_contract_json(json.loads(json.dumps(c)))
    assert canonical_contract_json(c).endswith("\n")
