import os, json, tempfile, subprocess, sys

def test_no_timestamps_validator_fails_on_nonempty():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "orders"), exist_ok=True)
        with open(os.path.join(d, "orders", "o.json"), "w") as f:
            json.dump({"order_id":"x","created_at":"2020-01-01"}, f)

        c = os.path.join(d, "contract.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "no_timestamps_fail",
                "goal": "reject timestamps",
                "invariants":["workdir_exists"],
                "validation_set":["no_timestamps:orders"],
                "success_criteria":["always"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)

        out = subprocess.check_output([sys.executable, "-m", "aurion", c, d, "--load-defaults"]).decode().strip()
        assert out == "ROLLBACK"
