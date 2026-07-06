import os, json, tempfile, subprocess, sys

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.proof import create_proof, verify_proof

def test_runtime_proof_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        # minimal workdir producing audit via core
        c = os.path.join(d, "c.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "proof_roundtrip",
                "goal": "proof roundtrip",
                "invariants":["workdir_exists"],
                "validation_set":["noop"],
                "success_criteria":["always"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)
        verdict = subprocess.check_output([sys.executable, "-m", "aurion", c, d, "--load-defaults"]).decode().strip()
        run_dir = os.path.join(d, "runs", "r1")
        proof_path = create_proof(run_dir, c, d, verdict, {"passed":1,"failed":0,"total":1,"returncode":0})
        ok, err = verify_proof(proof_path, c, d)
        assert ok is True and err is None
