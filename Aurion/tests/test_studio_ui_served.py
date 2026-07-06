from __future__ import annotations
import pytest

pytestmark = [pytest.mark.ui, pytest.mark.studio]

import socket
import threading
import tempfile

from studio.http_api import serve
from tests._helpers.http_client import http_text_url

def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()

def test_ui_index_served() -> None:
    with tempfile.TemporaryDirectory() as d:
        port = _free_port()
        t = threading.Thread(target=serve, args=(d, "127.0.0.1", port), daemon=True)
        t.start()

        st, html, _hdrs = http_text_url(f"http://127.0.0.1:{port}/", "GET")
        assert st == 200
        assert "Aurion Studio" in html
        assert "/orders" in html
