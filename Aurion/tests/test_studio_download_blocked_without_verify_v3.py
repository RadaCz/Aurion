from __future__ import annotations

import http.client
import json
import os
import tempfile
import threading
import time
import zipfile
from http.server import HTTPServer
from pathlib import Path

import studio.http_api as studio_http_api
from studio.http_api import Handler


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


def _write_exports_manifest_and_zip(*, work_root: Path) -> str:
    """Create exports/manifest.json and a dummy zip; return deliverable id."""
    exports = work_root / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    zpath = exports / "demo.zip"
    with zipfile.ZipFile(str(zpath), mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("hello.txt", "hello")
    import hashlib

    h = hashlib.sha256(zpath.read_bytes()).hexdigest()
    did = h[:16]
    mf = {
        "version": 1,
        "items": [
            {
                "id": did,
                "seq": 1,
                "kind": "bundle",
                "order_id": "o_demo",
                "stage": "DEMO_READY",
                "run_id": "r_demo",
                "sha256": h,
                "zip": "exports/demo.zip",
                "key_files": ["manifest.json", "receipt.json"],
            }
        ],
    }
    (exports / "manifest.json").write_text(json.dumps(mf, sort_keys=True, indent=2), encoding="utf-8")
    return did


def test_studio_download_blocked_when_verify_fails_then_allows_when_fixed() -> None:
    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d)
        did = _write_exports_manifest_and_zip(work_root=work_root)

        # Mismatch: receipt claims wrong sha.
        computed = _write_deliverable_trust_files(work_root=work_root, receipt_claim_sha256="00" * 32)

        httpd, port, _t = _start_studio_server(workdir=str(work_root))
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            conn.request("GET", f"/deliverables/{did}/download")
            resp = conn.getresponse()
            raw = resp.read()
            assert resp.status == 403, f"Expected 403, got {resp.status}, body={raw[:200]!r}"
            obj = json.loads(raw.decode("utf-8"))
            assert obj.get("status") == "error"
            assert obj.get("code") == "verify_failed"
            assert isinstance(obj.get("reason"), str)

            # Fix: receipt now matches computed sha.
            _write_deliverable_trust_files(work_root=work_root, receipt_claim_sha256=computed)
            conn2 = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            conn2.request("GET", f"/deliverables/{did}/download")
            resp2 = conn2.getresponse()
            raw2 = resp2.read()
            assert resp2.status == 200, f"Expected 200, got {resp2.status}, body={raw2[:200]!r}"
            assert len(raw2) > 10
            assert (resp2.getheader("Content-Type") or "").startswith("application/zip")

            # Audit log must exist and include both attempts (FAIL then PASS).
            audit = work_root / ".aurion" / "logs" / "studio_trust_audit.jsonl"
            assert audit.exists(), "Audit log missing"
            lines = audit.read_text(encoding="utf-8").splitlines()
            assert len(lines) >= 2
            last2 = [json.loads(lines[-2]), json.loads(lines[-1])]
            assert last2[0].get("action") == "download_latest"
            assert last2[0].get("ok") is False
            assert last2[1].get("action") == "download_latest"
            assert last2[1].get("ok") is True
        finally:
            httpd.shutdown()
            httpd.server_close()
