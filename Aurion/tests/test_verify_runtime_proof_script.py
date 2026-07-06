import os, json, tempfile, subprocess, sys

def test_verify_runtime_proof_script_ok():
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "c.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "verify_runtime_proof",
                "goal": "verify runtime proof script",
                "invariants":["workdir_exists"],
                "validation_set":["noop"],
                "success_criteria":["always"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)

        verdict = subprocess.check_output([sys.executable, "-m", "aurion", c, d, "--load-defaults"]).decode().strip()
        assert verdict in ("FREEZE", "ROLLBACK")

        subprocess.check_output([sys.executable, "-m", "aurion.tools.runtime_proof_cli",
                                 "--run-dir", os.path.join(d, "runs", "r1"),
                                 "--contract", c,
                                 "--workdir", d,
                                 "--verdict", verdict])

        out = subprocess.check_output([sys.executable, os.path.join("tools","verify_runtime_proof.py"),
                                       "--proof", os.path.join(d, "runs", "r1", "proof.json"),
                                       "--contract", c,
                                       "--workdir", d]).decode().strip()
        assert out == "OK"
