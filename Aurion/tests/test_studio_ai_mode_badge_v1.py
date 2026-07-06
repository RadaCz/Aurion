"""Studio AI-mode badge (v653): the order detail tells the truth about how it was built.

Invariant: the order must NOT claim live AI when a deterministic scaffold ran. With no ANTHROPIC_API_KEY,
the deliverable is built by the scaffold fallback, and /studio/order/status reports ai_mode accordingly.
"""

import socket
import tempfile
import threading
from pathlib import Path

import pytest

from studio.http_api import serve
from studio.ai_mode_status import read_ai_mode
from tests._helpers.http_client import http_json_url

pytestmark = [pytest.mark.api, pytest.mark.studio]


def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def test_read_ai_mode_handles_missing_marker(tmp_path):
    am = read_ai_mode(str(tmp_path), "no_such_order")
    assert am["mode"] == "n/a"


def test_customer_ui_renders_ai_mode_badge():
    html = (Path(__file__).resolve().parents[1] / "studio" / "ui" / "customer.html").read_text(encoding="utf-8")
    assert 'id="ai_mode_badge"' in html
    assert "/studio/order/status?order_id=" in html
    # the UI must label each mode (and never silently claim live AI)
    assert "deterministic_fallback" in html and "live_ai" in html and "config_error" in html


def test_order_status_reports_deterministic_fallback(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with tempfile.TemporaryDirectory() as d:
        port = _free_port()
        threading.Thread(target=serve, args=(d, "127.0.0.1", port), daemon=True).start()
        base = f"http://127.0.0.1:{port}"

        st, intake, _ = http_json_url(
            f"{base}/intake", "POST",
            body={"order_id": "ai_badge_o1", "product_id": "custom_ai_v1",
                  "options": {"description": "A CSV to JSON tool"},
                  "run_e2e": True, "auto_payment": True},
        )
        assert st == 200 and intake.get("status") == "ok", intake

        st2, detail, _ = http_json_url(f"{base}/studio/order/status?order_id=ai_badge_o1", "GET")
        assert st2 == 200, detail
        ai = detail.get("ai_mode") or {}
        assert ai.get("mode") == "deterministic_fallback", ai
        # Never claim live AI when the scaffold ran.
        assert ai.get("mode") != "live_ai"
