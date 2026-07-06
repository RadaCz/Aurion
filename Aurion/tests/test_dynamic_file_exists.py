import os, json, tempfile, subprocess, sys

def test_dynamic_file_exists_validator_and_criteria():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "nested"), exist_ok=True)
        with open(os.path.join(d, "nested", "x.json"), "w") as f:
            json.dump({"a":1}, f)

        c = os.path.join(d, "contract.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "dynamic_file_exists",
                "goal": "validate dynamic file exists",
                "invariants":["workdir_exists"],
                "validation_set":["file_exists:nested/x.json"],
                "success_criteria":["file_exists:nested/x.json"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)

        out = subprocess.check_output([sys.executable, "-m", "aurion", c, d, "--load-defaults"]).decode().strip()
        assert out == "FREEZE"
