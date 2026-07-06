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

from tools.studio_trust_gate_proof import export_studio_trust_gate_proof, verify_studio_trust_gate_v2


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


def _write_deliverable(*, work_root: Path, match: bool) -> None:
    d = work_root / "studio" / "out" / "demo"
    d.mkdir(parents=True, exist_ok=True)
    manifest = {"schema": "demo_manifest_v1", "items": [{"path": "demo.txt", "sha256": "abc"}]}
    manifest_bytes = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    manifest_path = d / "manifest.json"
    manifest_path.write_bytes(manifest_bytes)
    import hashlib

    h = hashlib.sha256(manifest_bytes).hexdigest()
    claimed = h if match else ("00" + h[2:])
    receipt = {"schema": "studio_receipt_v1", "manifest_sha256": claimed}
    (d / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2), encoding="utf-8")


def test_studio_trust_gate_proof_reads_from_work_root_and_matches() -> None:
    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d)
        _write_deliverable(work_root=work_root, match=True)

        obj = verify_studio_trust_gate_v2(work_root=work_root)
        assert obj.get("schema") == "studio_trust_gate_proof_v2"
        assert obj.get("ok") is True
        assert obj.get("reason") in (None, "")
        assert isinstance(obj.get("manifest_sha256"), str) and len(str(obj.get("manifest_sha256"))) == 64
        assert obj.get("manifest_sha256") == obj.get("receipt_manifest_sha256")

        out = export_studio_trust_gate_proof(repo_root=Path("."), work_root=work_root)
        raw = out.read_text(encoding="utf-8")
        obj2 = json.loads(raw)
        assert obj2.get("schema") == "studio_trust_gate_proof_v2"
        assert obj2.get("ok") is True


def test_studio_trust_gate_proof_fails_on_mismatch() -> None:
    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d)
        _write_deliverable(work_root=work_root, match=False)
        obj = verify_studio_trust_gate_v2(work_root=work_root)
        assert obj.get("ok") is False
        assert obj.get("reason") == "manifest_hash_mismatch"


def test_studio_verify_latest_endpoint_reflects_work_root_files() -> None:
    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d)
        _write_deliverable(work_root=work_root, match=True)

        httpd, port, _t = _start_studio_server(workdir=str(work_root))
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            conn.request("GET", "/api/studio/verify/latest")
            resp = conn.getresponse()
            raw = resp.read()
            assert resp.status == 200, f"Expected 200, got {resp.status}, body={raw[:200]!r}"
            obj = json.loads(raw.decode("utf-8"))
            assert obj.get("status") == "ok"
            verify = obj.get("verify")
            assert isinstance(verify, dict)
            assert verify.get("ok") is True

            # Now mutate to mismatch and verify FAIL.
            _write_deliverable(work_root=work_root, match=False)
            conn2 = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            conn2.request("GET", "/api/studio/verify/latest")
            resp2 = conn2.getresponse()
            raw2 = resp2.read()
            assert resp2.status == 200, f"Expected 200, got {resp2.status}, body={raw2[:200]!r}"
            obj2 = json.loads(raw2.decode("utf-8"))
            assert obj2.get("status") == "ok"
            v2 = obj2.get("verify")
            assert isinstance(v2, dict)
            assert v2.get("ok") is False
            assert v2.get("reason") == "manifest_hash_mismatch"
        finally:
            httpd.shutdown()
            httpd.server_close()
