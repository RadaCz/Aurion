import os, json, tempfile, subprocess, sys

def test_runtime_proof_cli_verify_mode_ok():
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "c.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "proof_verify_mode",
                "goal": "runtime proof verify",
                "invariants":["workdir_exists"],
                "validation_set":["noop"],
                "success_criteria":["always"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)
        verdict = subprocess.check_output([sys.executable, "-m", "aurion", c, d, "--load-defaults"]).decode().strip()
        run_dir = os.path.join(d, "runs", "r1")
        subprocess.check_output([sys.executable, "-m", "aurion.tools.runtime_proof_cli",
                                 "--run-dir", run_dir, "--contract", c, "--workdir", d, "--verdict", verdict,
                                 "--key-file", "audit.json"])
        out = subprocess.check_output([sys.executable, "-m", "aurion.tools.runtime_proof_cli",
                                       "--run-dir", run_dir, "--contract", c, "--workdir", d, "--verify"]).decode().strip()
        assert out == "OK"
