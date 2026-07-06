import os, json, tempfile, subprocess, sys

def test_aurion_orchestrator_runs_with_defaults():
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "c.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "orchestrator_defaults",
                "goal": "orchestrator defaults",
                "invariants":["workdir_exists"],
                "validation_set":["noop"],
                "success_criteria":["always"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)
        out = subprocess.check_output([sys.executable, "-m", "aurion", c, d, "--load-defaults"]).decode().strip()
        assert out == "FREEZE"
        assert os.path.exists(os.path.join(d, ".freeze"))
