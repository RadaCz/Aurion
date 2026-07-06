from __future__ import annotations

from typing import Any, Dict

from aurion.tools.factory_autopilot_cli import build_contract_from_work_item


def _base_work_item() -> Dict[str, Any]:
    return {
        "goal": "test",
        "scope": ["aurion_core/"],
        "success_criteria": ["file_exists:README.md"],
        "constraints": {"no_nondeterminism": True},
    }


def test_required_tests_defaults_to_core_smoke_when_missing() -> None:
    wi = _base_work_item()
    contract, _ = build_contract_from_work_item(wi)
    assert contract["required_tests"] == ["core_smoke"]


def test_required_tests_derives_core_full_for_medium_risk_when_missing() -> None:
    wi = _base_work_item()
    wi["risk_level"] = "MEDIUM"
    contract, _ = build_contract_from_work_item(wi)
    assert contract["required_tests"] == ["core_full"]


def test_required_tests_smoke_overrides_risk_when_missing() -> None:
    wi = _base_work_item()
    wi["risk_level"] = "MEDIUM"
    wi["smoke"] = True
    contract, _ = build_contract_from_work_item(wi)
    assert contract["required_tests"] == ["core_smoke"]
