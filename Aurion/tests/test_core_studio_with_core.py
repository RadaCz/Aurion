import pytest

pytestmark = [pytest.mark.studio]

import os, json, tempfile, subprocess, sys

def test_core_verdict_on_file_criteria():
    # Use orchestrator defaults for fixed paths (order.json/demo.json)
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "order.json"), "w") as f:
            json.dump({"x":1}, f)
        with open(os.path.join(d, "demo.json"), "w") as f:
            json.dump({"y":2}, f)

        c = os.path.join(d, "contract.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "studio_core_contract",
                "goal": "verify studio contract",
                "invariants":["workdir_exists"],
                "validation_set":["file_exists:order.json"],
                "success_criteria":["file_exists:demo.json"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)

        out = subprocess.check_output([sys.executable, "-m", "aurion", c, d, "--load-defaults"]).decode().strip()
        assert out == "FREEZE"
