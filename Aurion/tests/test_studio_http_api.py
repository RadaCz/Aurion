from __future__ import annotations
import pytest

pytestmark = [pytest.mark.studio]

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

def test_http_api_orders_runs_export() -> None:
    with tempfile.TemporaryDirectory() as d:
        advance_to_full(d, "o1", auto_payment=True)

        port = _free_port()
        t = threading.Thread(target=serve, args=(d, "127.0.0.1", port), daemon=True)
        t.start()

        st, orders, _hdrs = http_json_url(f"http://127.0.0.1:{port}/orders", "GET")
        assert st == 200
        assert any(o.get("order_id") == "o1" for o in (orders if isinstance(orders, list) else []))

        st2, runs, _hdrs2 = http_json_url(f"http://127.0.0.1:{port}/orders/o1/runs", "GET")
        assert st2 == 200
        assert any(r.get("stage") == "FULL_READY" for r in (runs if isinstance(runs, list) else []))

        st3, exp, _hdrs3 = http_json_url(
            f"http://127.0.0.1:{port}/orders/o1/export?stage=FULL_READY&latest=1&out=exports/o1_full.zip",
            "GET",
        )
        assert st3 == 200
        assert exp.get("stage") == "FULL_READY"
        assert isinstance(exp.get("sha256"), str) and len(exp["sha256"]) == 64
