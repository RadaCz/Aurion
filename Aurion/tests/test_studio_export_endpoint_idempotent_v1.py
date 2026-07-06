from __future__ import annotations

import hashlib
import json
import socket
import threading
import tempfile
from pathlib import Path

import pytest

pytestmark = [pytest.mark.studio]

from studio.http_api import serve
from studio.machine import advance_to_full
from tests._helpers.http_client import http_request


def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(65536)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def test_export_endpoint_idempotent_v1() -> None:
    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d)
        advance_to_full(d, "o1", auto_payment=True)

        port = _free_port()
        t = threading.Thread(target=serve, args=(d, "127.0.0.1", port), daemon=True)
        t.start()

        path = "/orders/o1/export?stage=FULL_READY&latest=1&out=exports/o1_full.zip"
        st1, raw1, _hdrs1 = http_request("127.0.0.1", port, "GET", path)
        st2, raw2, _hdrs2 = http_request("127.0.0.1", port, "GET", path)
        assert st1 == 200
        assert st2 == 200
        assert raw1 == raw2

        obj = json.loads(raw1.decode("utf-8"))
        assert obj.get("stage") == "FULL_READY"
        assert isinstance(obj.get("bundle_sha256"), str) and len(obj["bundle_sha256"]) == 64
        assert isinstance(obj.get("manifest_sha256"), str) and len(obj["manifest_sha256"]) == 64
        assert isinstance(obj.get("receipt_sha256"), str) and len(obj["receipt_sha256"]) == 64

        zip_path = work_root / str(obj.get("zip"))
        assert zip_path.is_file()
        assert _sha256_file(zip_path) == obj.get("bundle_sha256")

        demo_dir = work_root / "studio" / "out" / "demo"
        manifest_path = demo_dir / "manifest.json"
        receipt_path = demo_dir / "receipt.json"
        assert manifest_path.is_file()
        assert receipt_path.is_file()
        assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == obj.get("manifest_sha256")
        assert hashlib.sha256(receipt_path.read_bytes()).hexdigest() == obj.get("receipt_sha256")
