from __future__ import annotations

import tempfile

from tests._helpers.studio_server import start_studio_server_thread
from studio.machine import advance_to_full
from tests._helpers.http_client import http_json_url




def test_deliverables_endpoint_lists_items() -> None:
    with tempfile.TemporaryDirectory() as d:
        advance_to_full(d, "o1", auto_payment=True)
        _httpd, port = start_studio_server_thread(d)

        # Force at least one export so deliverables list is non-empty.
        _st, _obj, _hdrs = http_json_url(
            f"http://127.0.0.1:{port}/orders/o1/export?stage=FULL_READY&latest=1&out=exports/o1_full.zip",
            "GET",
        )

        st, resp, _hdrs = http_json_url(f"http://127.0.0.1:{port}/deliverables", "GET")
        assert st == 200

        # /deliverables returns {"status": "ok", "deliverables": [...]} (preferred)
        if isinstance(resp, dict) and "deliverables" in resp:
            items = resp["deliverables"]
        else:
            items = resp if isinstance(resp, list) else []

        assert len(items) >= 1
        assert items[-1]["order_id"] == "o1"
