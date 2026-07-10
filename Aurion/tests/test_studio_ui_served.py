from __future__ import annotations
import pytest

pytestmark = [pytest.mark.ui, pytest.mark.studio]

import tempfile

from tests._helpers.studio_server import start_studio_server_thread
from tests._helpers.http_client import http_text_url


def test_ui_index_served() -> None:
    with tempfile.TemporaryDirectory() as d:
        _httpd, port = start_studio_server_thread(d)

        st, html, _hdrs = http_text_url(f"http://127.0.0.1:{port}/", "GET")
        assert st == 200
        assert "Aurion Studio" in html
        assert "/orders" in html
