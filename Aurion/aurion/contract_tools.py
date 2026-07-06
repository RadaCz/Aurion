from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from aurion_core.repo_guard import assert_path_not_in_repo

def make_contract(
    contract_id: str,
    goal: str,
    invariants=None,
    validation_set=None,
    success_criteria=None,
    forbidden_actions=None,
    limits=None,
):
    return {
        "contract_id": str(contract_id),
        "goal": str(goal),
        "invariants": invariants or ["workdir_exists"],
        "validation_set": validation_set or ["noop"],
        "success_criteria": success_criteria or ["always"],
        "forbidden_actions": forbidden_actions or [],
        "limits": limits or {"max_iterations": 1, "time_budget_sec": 1},
    }

def save_contract(path, contract):
    p = assert_path_not_in_repo(Path(path))
    with open(p, "w", encoding="utf-8") as f:
        f.write(canonical_dumps(contract) + "\n")
