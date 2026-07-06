import os, json, tempfile
from aurion.extensions.registry import clear_all, register_validator, register_criteria
from aurion_core.runtime import run as core_run

def test_rollback_restores_previous_freeze_snapshot():
    with tempfile.TemporaryDirectory() as d:
        clear_all()
        register_validator("noop", lambda wd: {"ok": True})
        register_criteria("always", lambda wd: True)

        c1 = os.path.join(d, "c1.json")
        with open(c1, "w") as f:
            json.dump({
                "contract_id": "rollback_freeze_first",
                "goal": "create freeze snapshot",
                "invariants":["workdir_exists"],
                "validation_set":["noop"],
                "success_criteria":["always"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)

        with open(os.path.join(d, "state.txt"), "w") as f:
            f.write("A")
        assert core_run(c1, d) == "FREEZE"

        with open(os.path.join(d, "state.txt"), "w") as f:
            f.write("B")

        register_criteria("never", lambda wd: False)
        c2 = os.path.join(d, "c2.json")
        with open(c2, "w") as f:
            json.dump({
                "contract_id": "rollback_second",
                "goal": "force rollback",
                "invariants":["workdir_exists"],
                "validation_set":["noop"],
                "success_criteria":["never"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)

        assert core_run(c2, d) == "ROLLBACK"
        with open(os.path.join(d, "state.txt")) as f:
            assert f.read() == "A"
