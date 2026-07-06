from __future__ import annotations

from aurion_core.truth import TruthContract
from aurion_core.schema_registry import TRUTH_SCHEMA_SPECS


def test_truth_schema_registry_covers_truth_contract_json_files() -> None:
    """Every truth JSON file defined by the Truth Contract must have a schema spec."""
    contract = TruthContract.v1()
    missing = []
    for rel in contract.truth_files:
        if not rel.endswith(".json"):
            continue
        name = rel.split("/")[-1]
        if name not in TRUTH_SCHEMA_SPECS:
            missing.append(name)
    assert missing == []
