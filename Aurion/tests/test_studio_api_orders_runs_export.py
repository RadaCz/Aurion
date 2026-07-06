import pytest

pytestmark = [pytest.mark.api, pytest.mark.studio]

import os, tempfile
from studio.machine import advance
from studio.api import list_orders, list_runs, latest_run, export_run_bundle

def test_studio_api_lists_and_exports_deterministically():
    with tempfile.TemporaryDirectory() as d:
        # create two orders and advance runs
        # machine_cli is "one step", so to reach FULL_READY we advance twice
        advance(d, "b_002", auto_payment=False)      # NEW -> PAYMENT_REQUIRED
        advance(d, "b_002", auto_payment=True)       # PAYMENT_REQUIRED -> FULL_READY
        advance(d, "a_001", auto_payment=False)      # NEW -> PAYMENT_REQUIRED

        orders = list_orders(d)
        assert [o["order_id"] for o in orders] == ["a_001", "b_002"]

        r = latest_run(d, "b_002", stage="FULL_READY")
        assert r is not None

        runs = list_runs(d, "b_002")
        assert any(x["stage"] == "FULL_READY" for x in runs)

        out1 = os.path.join(d, "out1.zip")
        out2 = os.path.join(d, "out2.zip")
        h1 = export_run_bundle(d, "b_002", r["stage"], r["run_id"], out1)
        h2 = export_run_bundle(d, "b_002", r["stage"], r["run_id"], out2)
        assert h1 == h2
        assert os.path.getsize(out1) == os.path.getsize(out2)
