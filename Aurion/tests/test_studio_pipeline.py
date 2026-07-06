import pytest

pytestmark = [pytest.mark.studio]

import os, json, tempfile, subprocess, sys
from studio.pipeline import process_all

def test_studio_pipeline_demo_then_full():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "orders"), exist_ok=True)
        order = {
            "order_id": "demo_001",
            "status": "NEW",
            "order_data": {
                "demo_spec": {"template_id": "python_cli", "options": {}},
                "full_spec": {"template_id": "python_cli", "options": {}}
            }
        }
        with open(os.path.join(d, "orders", "demo_001.json"), "w") as f:
            json.dump(order, f, indent=2)

        r1 = process_all(d)
        assert r1["orders_processed"] == 1
        with open(os.path.join(d, "orders", "demo_001.json")) as f:
            o = json.load(f)
        assert o["status"] == "PAYMENT_REQUIRED"
        assert os.path.exists(os.path.join(d, "outputs", "demo_001", "demo.json"))

        # add payment and process again => full
        os.makedirs(os.path.join(d, "payments"), exist_ok=True)
        with open(os.path.join(d, "payments", "demo_001.json"), "w") as f:
            json.dump({"order_id":"demo_001","status":"PAID"}, f, indent=2)

        r2 = process_all(d)
        assert r2["orders_processed"] == 1
        with open(os.path.join(d, "orders", "demo_001.json")) as f:
            o2 = json.load(f)
        assert o2["status"] == "FULL_READY"
        assert os.path.exists(os.path.join(d, "outputs", "demo_001", "full.json"))
