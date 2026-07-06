import os, json, tempfile
from aurion.extensions.registry import register_patch, clear_all, register_validator, register_criteria
from aurion_core.runtime import run as core_run

def test_patch_runs_before_running():
    with tempfile.TemporaryDirectory() as d:
        clear_all()
        register_validator("noop", lambda wd: {"ok": True})
        register_criteria("always", lambda wd: True)

        def patch(workdir, audit):
            with open(os.path.join(workdir, "patched.txt"), "w") as f:
                f.write("1")
            audit.record("PATCH_APPLIED", "patched.txt")

        register_patch(patch)

        c = os.path.join(d, "c.json")
        with open(c, "w") as f:
            json.dump({
                "contract_id": "patch_runs_before",
                "goal": "patch runs before validation",
                "invariants":["workdir_exists"],
                "validation_set":["noop"],
                "success_criteria":["always"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)
        out = core_run(c, d)
        assert out == "FREEZE"
        assert os.path.exists(os.path.join(d, "patched.txt"))
