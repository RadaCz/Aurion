"""Regression: GET /studio/order/status?order_id=<id> returns the order (no crash).

Previously the handler called an undefined `_read_json` -> NameError, which is
not in the surrounding except tuple, so the request handler crashed and the
client saw RemoteDisconnected. This locks the single-order alias endpoint.
"""

from __future__ import annotations

import os
import threading
from http.server import HTTPServer

import pytest
from tools.net_bind_v1 import REUSE_ADDRESS, bind_socket_exclusively

pytestmark = [pytest.mark.api, pytest.mark.studio, pytest.mark.contract]


class _Reuse(HTTPServer):
    allow_reuse_address = REUSE_ADDRESS

    def server_bind(self):
        bind_socket_exclusively(self.socket)
        HTTPServer.server_bind(self)


def test_studio_single_order_status_alias_returns_order(tmp_path) -> None:
    import studio.http_api as smod
    from tests._helpers.http_client import http_json

    httpd = _Reuse(("127.0.0.1", 0), smod.Handler)
    httpd.workdir = str(tmp_path)  # type: ignore[attr-defined]
    httpd.ui_root = os.path.join(os.path.dirname(smod.__file__), "ui")  # type: ignore[attr-defined]
    port = int(httpd.server_address[1])
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    try:
        _, cat, _ = http_json("127.0.0.1", port, "GET", "/catalog")
        featured = str((cat or {}).get("featured_template_id") or "") if isinstance(cat, dict) else ""
        assert featured, "catalog has no featured template"

        _, order, _ = http_json("127.0.0.1", port, "POST", "/studio/order/create",
                                 body={"template_id": featured, "options": {}})
        oid = str((order or {}).get("order_id") or "") if isinstance(order, dict) else ""
        assert oid, "order not created"

        st, body, _ = http_json("127.0.0.1", port, "GET", f"/studio/order/status?order_id={oid}")
    finally:
        httpd.shutdown()
        httpd.server_close()
        th.join(timeout=2.0)

    assert st == 200, f"expected 200, got {st} ({body!r})"
    assert isinstance(body, dict)
    assert body.get("status") == "ok"
    assert body.get("order_id") == oid
    assert "order" in body and "payment" in body
