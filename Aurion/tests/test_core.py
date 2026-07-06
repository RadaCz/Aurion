import subprocess, sys, json, os, tempfile
from aurion_core.audit import AuditLog
from aurion_core.ports import TELEMETRY

def test_full_organism_path():
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "c.json")
        with open(c,"w") as f:
            json.dump({
                "contract_id": "test_contract",
                "goal": "verify core verdict flow",
                "invariants":["workdir_exists"],
                "success_criteria":["always"],
                "validation_set":["noop"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)
        out = subprocess.check_output([sys.executable, "-m", "aurion_core", c, d]).decode().strip()
        assert out == "FREEZE"
        assert os.path.exists(os.path.join(d, ".freeze"))
        assert AuditLog.replay(os.path.join(d, "audit.json")) is True
        assert os.path.exists(os.path.join(d, "verdict.json"))

def test_deterministic_verdict():
    def _run_once(tmpdir):
        c = os.path.join(tmpdir, "c.json")
        with open(c,"w") as f:
            json.dump({
                "contract_id": "determinism_contract",
                "goal": "deterministic verdict",
                "invariants":["workdir_exists"],
                "success_criteria":["always"],
                "validation_set":["noop"],
                "forbidden_actions": [],
                "limits": {"max_iterations": 1, "time_budget_sec": 1}
            }, f)
        subprocess.check_output([sys.executable, "-m", "aurion_core", c, tmpdir]).decode().strip()
        with open(os.path.join(tmpdir, "verdict.json"), "r", encoding="utf-8") as f:
            return f.read()

    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        v1 = _run_once(d1)
        v2 = _run_once(d2)
        assert v1 == v2

def test_telemetry_counts():
    assert TELEMETRY["runs"] >= 0
