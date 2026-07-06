from __future__ import annotations

import socket
import threading
import tempfile

from studio.http_api import serve
from studio.machine import advance_to_full
from tests._helpers.http_client import http_json_url


def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def test_deliverables_endpoint_lists_items() -> None:
    with tempfile.TemporaryDirectory() as d:
        advance_to_full(d, "o1", auto_payment=True)
        port = _free_port()
        t = threading.Thread(target=serve, args=(d, "127.0.0.1", port), daemon=True)
        t.start()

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
