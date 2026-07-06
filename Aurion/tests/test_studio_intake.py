import pytest

pytestmark = [pytest.mark.studio]

import os, json, tempfile
from studio.intake import create_order, confirm_payment
from studio.pipeline import process_all

def test_intake_creates_order_and_payment_and_pipeline_runs():
    with tempfile.TemporaryDirectory() as d:
        create_order(d, "o1")
        r1 = process_all(d)
        assert r1["orders_processed"] == 1
        confirm_payment(d, "o1")
        r2 = process_all(d)
        assert r2["orders_processed"] == 1
        assert os.path.exists(os.path.join(d, "outputs", "o1", "full.json"))
