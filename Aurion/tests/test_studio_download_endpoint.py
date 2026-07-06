from __future__ import annotations
import pytest

pytestmark = [pytest.mark.studio]

import hashlib
import socket
import threading
import tempfile

from studio.http_api import serve
from studio.machine import advance_to_full
from tests._helpers.http_client import http_json_url, http_request

def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()

def test_download_zip_and_hash() -> None:
    with tempfile.TemporaryDirectory() as d:
        advance_to_full(d, "o1", auto_payment=True)
        port = _free_port()
        t = threading.Thread(target=serve, args=(d, "127.0.0.1", port), daemon=True)
        t.start()

        # Export to get sha256 metadata.
        st, meta, _hdrs = http_json_url(
            f"http://127.0.0.1:{port}/orders/o1/export?stage=FULL_READY&latest=1&out=exports/o1_full.zip",
            "GET",
        )
        assert st == 200
        assert isinstance(meta, dict)
        assert isinstance(meta.get("sha256"), str) and len(meta["sha256"]) == 64

        # Download bytes and compare sha256.
        st2, raw, _hdrs2 = http_request(
            "127.0.0.1",
            port,
            "GET",
            "/orders/o1/download?stage=FULL_READY&latest=1&out=exports/o1_full.zip",
        )
        assert st2 == 200
        h = hashlib.sha256(raw).hexdigest()
        assert h == meta["sha256"]

def test_download_blocks_unsafe_out() -> None:
    with tempfile.TemporaryDirectory() as d:
        advance_to_full(d, "o1", auto_payment=True)
        port = _free_port()
        t = threading.Thread(target=serve, args=(d, "127.0.0.1", port), daemon=True)
        t.start()

        # Path traversal must be rejected.
        st, _raw, _hdrs = http_request(
            "127.0.0.1",
            port,
            "GET",
            "/orders/o1/download?stage=FULL_READY&latest=1&out=../pwn.zip",
        )
        assert st in (400, 403, 404)
