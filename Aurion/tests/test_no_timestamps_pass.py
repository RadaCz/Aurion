import os, json, tempfile, subprocess, sys

def test_no_timestamps_validator_passes_on_empty_fields():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "orders"), exist_ok=True)
        with open(os.path.join(d, "orders", "o.json"), "w") as f:
            json.dump({"order_id":"x","created_at":"","updated_at":""}, f)

        c = os.path.join(d, "contract.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "no_timestamps_pass",
                "goal": "accept empty timestamps",
                "invariants":["workdir_exists"],
                "validation_set":["no_timestamps:orders"],
                "success_criteria":["always"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)

        out = subprocess.check_output([sys.executable, "-m", "aurion", c, d, "--load-defaults"]).decode().strip()
        assert out == "FREEZE"
