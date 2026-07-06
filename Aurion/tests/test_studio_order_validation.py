import pytest

pytestmark = [pytest.mark.studio]

import json
import os
import tempfile

from studio.pipeline import process_all

def test_invalid_order_fails_validation_and_is_marked(tmp_path):
    workdir = str(tmp_path)
    os.makedirs(os.path.join(workdir, "orders"), exist_ok=True)

    bad = {
        "order_id": "bad1",
        "status": "NEW",
        "customer_id": "cust_test",
        "order_data": {
            "demo_spec": {"template_id": "does_not_exist", "options": {}},
            "full_spec": {"template_id": "does_not_exist", "options": {}},
        },
        "created_at": "",
        "updated_at": "",
    }
    op = os.path.join(workdir, "orders", "bad1.json")
    with open(op, "w", encoding="utf-8") as f:
        json.dump(bad, f, indent=2, sort_keys=True)

    res = process_all(workdir)
    assert res["status"] == "ok"
    assert res["orders_processed"] == 1

    with open(op, "r", encoding="utf-8") as f:
        saved = json.load(f)
    assert saved["status"] == "FAILED_VALIDATION"
    assert saved.get("error", {}).get("code") == "unknown_template"
    assert not os.path.exists(os.path.join(workdir, "outputs", "bad1"))
