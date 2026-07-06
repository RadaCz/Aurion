"""Studio money-path HTTP E2E for the flagship custom_ai_v1 product (Blok 642 / P0.9).

Proves over REAL HTTP that custom_ai_v1 is not just *orderable* (catalog) but *deliverable*:
    POST /intake product_id=custom_ai_v1   -> 200, order created
    POST /pay   order_id, run_e2e=true     -> 200, bundle_verify.status == "ok"
    -> export zip exists on disk
And that with NO ANTHROPIC_API_KEY the generator fails SOFT to the deterministic scaffold
(the whole flow still completes), rather than erroring the paid order.
"""

from __future__ import annotations

import os
import socket
import tempfile
import threading

import pytest

from studio.http_api import serve
from tests._helpers.http_client import http_json_url

pytestmark = [pytest.mark.api, pytest.mark.studio]


def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def test_custom_ai_v1_http_e2e_delivers_with_scaffold_fallback(monkeypatch) -> None:
    # Force the deterministic scaffold path: no AI key configured.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with tempfile.TemporaryDirectory() as d:
        port = _free_port()
        threading.Thread(target=serve, args=(d, "127.0.0.1", port), daemon=True).start()
        base = f"http://127.0.0.1:{port}"

        # 1) Order the flagship product by product_id (was 400 unknown_template before catalog fix).
        st, intake, _ = http_json_url(
            f"{base}/intake", "POST",
            body={
                "order_id": "custom_ai_http_e2e",
                "product_id": "custom_ai_v1",
                "options": {"description": "A small Python tool that converts CSV to JSON"},
            },
        )
        assert st == 200, f"intake failed: {st} {intake}"
        assert intake.get("status") == "ok", intake
        order_id = intake.get("order_id") or "custom_ai_http_e2e"

        # 2) Pay and run E2E to a full, verifiable delivery.
        st2, pay, _ = http_json_url(
            f"{base}/pay", "POST",
            body={"order_id": order_id, "run_e2e": True},
        )
        assert st2 == 200, f"pay failed: {st2} {pay}"
        assert pay.get("status") == "ok", pay
        verify = (pay.get("e2e") or {}).get("bundle_verify") or {}
        assert verify.get("status") == "ok", f"bundle did not verify: {pay.get('e2e')}"

        # 3) The exported deliverable ZIP exists on disk.
        zip_path = verify.get("zip_path")
        assert zip_path and os.path.exists(zip_path), f"export zip missing: {zip_path}"
        assert os.path.getsize(zip_path) > 0
