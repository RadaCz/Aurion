
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .errors import ContractError

REQUIRED = {
    "contract_id",
    "goal",
    "invariants",
    "success_criteria",
    "validation_set",
    "forbidden_actions",
    "limits",
}

LIMIT_FIELDS = {"max_iterations", "time_budget_sec"}


def _is_str_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_contract(contract: Dict[str, Any]) -> bool:
    if not isinstance(contract, dict):
        raise ContractError("contract must be an object")
    missing = REQUIRED - set(contract.keys())
    if missing:
        raise ContractError(f"Missing contract keys: {sorted(missing)}")

    if not isinstance(contract.get("contract_id"), str):
        raise ContractError("contract_id must be string")
    if not isinstance(contract.get("goal"), str):
        raise ContractError("goal must be string")

    if not _is_str_list(contract.get("invariants")):
        raise ContractError("invariants must be list[str]")
    if not _is_str_list(contract.get("success_criteria")):
        raise ContractError("success_criteria must be list[str]")
    if not _is_str_list(contract.get("validation_set")):
        raise ContractError("validation_set must be list[str]")
    if not _is_str_list(contract.get("forbidden_actions")):
        raise ContractError("forbidden_actions must be list[str]")

    limits = contract.get("limits")
    if not isinstance(limits, dict):
        raise ContractError("limits must be object")
    missing_limits = LIMIT_FIELDS - set(limits.keys())
    if missing_limits:
        raise ContractError(f"Missing limits keys: {sorted(missing_limits)}")
    if not _is_int(limits.get("max_iterations")):
        raise ContractError("limits.max_iterations must be int")
    if not _is_int(limits.get("time_budget_sec")):
        raise ContractError("limits.time_budget_sec must be int")
    return True


def load_contract(path: str | Path) -> Dict[str, Any]:
    if path is None:
        raise ContractError("contract path is required")
    p = Path(path)
    if not p.exists():
        raise ContractError(f"contract not found: {p}")
    try:
        raw = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise ContractError(f"cannot read contract: {p}") from exc
    try:
        contract = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ContractError(f"invalid contract json: {p}") from exc
    validate_contract(contract)
    return contract
