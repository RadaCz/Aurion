import os, json, tempfile

import pytest
pytestmark = [pytest.mark.t0, pytest.mark.determinism]

from studio.pipeline import process_all

def test_order_processing_is_deterministic_sorted():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "orders"), exist_ok=True)
        for oid in ["b_002","a_001","c_003"]:
            with open(os.path.join(d, "orders", f"{oid}.json"), "w") as f:
                json.dump({"order_id": oid, "status":"NEW", "order_data":{}}, f)
        r = process_all(d)
        assert r["status"] == "ok"
        # ledger order should be a_001, b_002, c_003
        with open(os.path.join(d, "studio_ledger.json")) as f:
            led = json.load(f)
        assert [e["order_id"] for e in led] == ["a_001","b_002","c_003"]
