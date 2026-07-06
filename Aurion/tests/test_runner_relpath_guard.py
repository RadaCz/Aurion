import os, json, tempfile, subprocess, sys

def test_runner_blocks_path_traversal_file_exists():
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "c.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "relpath_guard",
                "goal": "block path traversal",
                "invariants":["workdir_exists"],
                "validation_set":["file_exists:../secret.json"],
                "success_criteria":["always"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)
        out = subprocess.check_output([sys.executable, "-m", "aurion", c, d, "--load-defaults"]).decode().strip()
        assert out == "ROLLBACK"
