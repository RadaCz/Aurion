import pytest

pytestmark = [pytest.mark.contract]

import os, json, tempfile, pytest
from aurion.extensions.registry import clear_all, register_validator, register_criteria
from aurion_core.runtime import run as core_run
from aurion_core.errors import ContractError

def test_missing_validator_rolls_back():
    with tempfile.TemporaryDirectory() as d:
        clear_all()
        register_criteria("always", lambda wd: True)
        c = os.path.join(d, "c.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "missing_validator_contract",
                "goal": "missing validator should rollback",
                "invariants":["workdir_exists"],
                "validation_set":["nope"],
                "success_criteria":["always"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)
        assert core_run(c, d) == "ROLLBACK"

def test_missing_contract_key_raises():
    with tempfile.TemporaryDirectory() as d:
        clear_all()
        register_validator("noop", lambda wd: {"ok": True})
        register_criteria("always", lambda wd: True)
        c = os.path.join(d, "c.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "missing_key_contract",
                "goal": "missing keys should error",
                "invariants":["workdir_exists"],
                "validation_set":["noop"]
            }, f)
        with pytest.raises(ContractError):
            core_run(c, d)
