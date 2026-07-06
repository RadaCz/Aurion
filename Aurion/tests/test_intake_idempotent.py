import os, json, tempfile
from studio.intake import create_order

def test_create_order_is_idempotent_no_overwrite():
    with tempfile.TemporaryDirectory() as d:
        p = create_order(d, "x1")
        with open(p, "r") as f:
            o = json.load(f)
        o["status"] = "PAYMENT_REQUIRED"
        with open(p, "w") as f:
            json.dump(o, f, indent=2)
        p2 = create_order(d, "x1")  # should not overwrite
        with open(p2, "r") as f:
            o2 = json.load(f)
        assert o2["status"] == "PAYMENT_REQUIRED"
