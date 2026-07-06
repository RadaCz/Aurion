from __future__ import annotations

import http.client
import json
import os
import tempfile
import threading
import time
from http.server import HTTPServer
from pathlib import Path

import studio.http_api as studio_http_api
from studio.http_api import Handler
from studio.machine import advance_to_full


def _start_studio_server(*, workdir: str) -> tuple[HTTPServer, int, threading.Thread]:
    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    httpd.workdir = workdir
    here = os.path.dirname(studio_http_api.__file__)
    httpd.ui_root = os.path.join(here, "ui")

    port = int(httpd.server_address[1])
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    deadline = time.monotonic() + 2.0
    last_err: str | None = None
    while time.monotonic() < deadline:
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            conn.request("GET", "/health")
            resp = conn.getresponse()
            resp.read()
            if resp.status == 200:
                return httpd, port, thread
        except (OSError, TimeoutError, ConnectionError, http.client.RemoteDisconnected) as e:
            last_err = repr(e)

    raise AssertionError(f"Studio server not ready; last_err={last_err}")


def _write_deliverable_trust_files(*, work_root: Path, receipt_claim_sha256: str) -> str:
    """Write studio/out/demo/{manifest.json,receipt.json} and return computed manifest sha256."""
    d = work_root / "studio" / "out" / "demo"
    d.mkdir(parents=True, exist_ok=True)
    manifest = {"schema": "demo_manifest_v1", "items": [{"path": "demo.txt", "sha256": "abc"}]}
    manifest_bytes = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    (d / "manifest.json").write_bytes(manifest_bytes)

    import hashlib

    computed = hashlib.sha256(manifest_bytes).hexdigest()
    receipt = {"schema": "studio_receipt_v1", "manifest_sha256": str(receipt_claim_sha256)}
    (d / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    return computed


def test_studio_payment_gate_blocks_full_until_paid_then_allows_then_verify_still_wins() -> None:
    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d)
        # Create a FULL_READY run + artifacts.
        advance_to_full(str(work_root), "o_pay", auto_payment=True)

        # Ensure verify gate can PASS (trust files match).
        computed = _write_deliverable_trust_files(work_root=work_root, receipt_claim_sha256="00" * 32)
        _write_deliverable_trust_files(work_root=work_root, receipt_claim_sha256=computed)

        # Start with no entitlements file => unpaid => FULL download must be 402.
        ent = work_root / ".aurion" / "status" / "studio_entitlements.json"
        if ent.exists():
            ent.unlink()

        httpd, port, _t = _start_studio_server(workdir=str(work_root))
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            conn.request("GET", "/orders/o_pay/download?stage=FULL_READY&latest=1&out=exports/o_pay_full.zip")
            resp = conn.getresponse()
            raw = resp.read()
            assert resp.status == 402, f"Expected 402, got {resp.status}, body={raw[:200]!r}"
            obj = json.loads(raw.decode("utf-8"))
            assert obj.get("status") == "error"
            assert obj.get("code") == "payment_required"

            # Pay => entitlements become paid => FULL download returns zip bytes.
            conn2 = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            body = json.dumps({"order_id": "o_pay", "adapter": "local_marker", "payload": {}}).encode("utf-8")
            conn2.request("POST", "/pay", body=body, headers={"Content-Type": "application/json"})
            resp2 = conn2.getresponse()
            raw2 = resp2.read()
            assert resp2.status == 200, f"Expected 200, got {resp2.status}, body={raw2[:200]!r}"
            obj2 = json.loads(raw2.decode("utf-8"))
            assert obj2.get("status") == "ok"

            conn3 = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            conn3.request("GET", "/orders/o_pay/download?stage=FULL_READY&latest=1&out=exports/o_pay_full.zip")
            resp3 = conn3.getresponse()
            raw3 = resp3.read()
            assert resp3.status == 200, f"Expected 200, got {resp3.status}, body={raw3[:200]!r}"
            assert len(raw3) > 50
            assert (resp3.getheader("Content-Type") or "").startswith("application/zip")

            # Even when paid, a verify FAIL must block download (403 verify_failed).
            _write_deliverable_trust_files(work_root=work_root, receipt_claim_sha256="11" * 32)
            conn4 = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            conn4.request("GET", "/orders/o_pay/download?stage=FULL_READY&latest=1&out=exports/o_pay_full.zip")
            resp4 = conn4.getresponse()
            raw4 = resp4.read()
            assert resp4.status == 403, f"Expected 403, got {resp4.status}, body={raw4[:200]!r}"
            obj4 = json.loads(raw4.decode("utf-8"))
            assert obj4.get("status") == "error"
            assert obj4.get("code") == "verify_failed"
        finally:
            httpd.shutdown()
            httpd.server_close()
