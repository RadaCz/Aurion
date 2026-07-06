import pytest

pytestmark = [pytest.mark.studio]

import os, tempfile
from studio.flow import run_flow

def test_studio_flow_auto_payment_makes_full_ready():
    with tempfile.TemporaryDirectory() as d:
        res = run_flow(d, "x1", auto_payment=True, run_dir=os.path.join(d, "runs", "flow"))
        assert res["demo_verdict"] == "FREEZE"
        assert res["full_verdict"] == "FREEZE"
        assert os.path.exists(os.path.join(d, "outputs", "x1", "demo.json"))
        assert os.path.exists(os.path.join(d, "outputs", "x1", "full.json"))
        assert res["proof_path"] is not None
