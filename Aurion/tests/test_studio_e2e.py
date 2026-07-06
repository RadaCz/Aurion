import pytest

pytestmark = [pytest.mark.studio, pytest.mark.e2e]

import os, tempfile
from studio.e2e import run_e2e

def test_studio_e2e_flow():
    with tempfile.TemporaryDirectory() as d:
        res = run_e2e(d, order_id="demo_001", run_dir=None, auto_payment=True)
        assert res["demo_verdict"] == "FREEZE"
        assert res["full_verdict"] in ("FREEZE","ROLLBACK")  # should freeze with payment
        assert os.path.exists(os.path.join(d, "outputs", "demo_001", "demo.json"))
        assert os.path.exists(os.path.join(d, "outputs", "demo_001", "full.json"))
