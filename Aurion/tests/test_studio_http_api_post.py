from __future__ import annotations
import pytest

pytestmark = [pytest.mark.api, pytest.mark.studio]

import socket
import threading
import tempfile

from studio.http_api import serve
from tests._helpers.http_client import http_json_url

def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()

def test_http_api_intake_and_backlog_run() -> None:
    with tempfile.TemporaryDirectory() as d:
        port = _free_port()
        t = threading.Thread(target=serve, args=(d, "127.0.0.1", port), daemon=True)
        t.start()

        st, intake, _hdrs = http_json_url(
            f"http://127.0.0.1:{port}/intake",
            "POST",
            body={
                "order_id": "web_o1",
                "template_id": "python_cli",
                "options": {"tool_name": "webtool"},
                "run": False,
            },
        )
        assert st == 200
        assert intake.get("status") == "ok"

        st2, orders, _hdrs2 = http_json_url(f"http://127.0.0.1:{port}/orders", "GET")
        assert st2 == 200
        assert any(o.get("order_id") == "web_o1" for o in (orders if isinstance(orders, list) else []))

        # First backlog run should stop at PAYMENT_REQUIRED (no bundle yet).
        st3, res1, _hdrs3 = http_json_url(f"http://127.0.0.1:{port}/backlog/run", "POST", body={"limit": 10})
        assert st3 == 200
        assert res1.get("status") == "ok"
        assert any(
            r.get("order_id") == "web_o1" and r.get("full_verdict") == "PAYMENT_REQUIRED"
            for r in (res1.get("results") if isinstance(res1, dict) else [])
        )

        # Simulate payment and run E2E to completion.
        st4, pay, _hdrs4 = http_json_url(
            f"http://127.0.0.1:{port}/pay",
            "POST",
            body={"order_id": "web_o1", "run_e2e": True},
        )
        assert st4 == 200
        assert pay.get("status") == "ok"
        assert pay.get("e2e", {}).get("bundle_verify", {}).get("status") == "ok"
