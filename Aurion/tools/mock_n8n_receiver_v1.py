"""Mock n8n webhook receiver (STUDIO_FIRST_WORKING_AUTOMATION).

A LOCAL test double for an n8n webhook — NOT real n8n. It binds only to
localhost, verifies the HMAC signature, records each action_id, returns
deterministic outcomes and treats a repeated action_id as a duplicate
success WITHOUT repeating the effect.

Scripted outcomes let the gate exercise the delivery state machine. The
per-action outcome is chosen deterministically:
- default: success
- an action whose id (or an `X-Aurion-Test-Mode` header) selects a mode:
    success | temp_then_success | permanent | timeout | malformed

The receiver keeps its accepted action ids in memory (a real n8n would use
its own idempotency). It never reaches back into Studio.

Programmatic use (gate/tests):
    rx = MockReceiver(secret="...")
    rx.start()            # -> rx.url
    ...                   # point AURION_STUDIO_WEBHOOK_URL at rx.url
    rx.accepted_ids       # set of delivered action ids (effects applied once)
    rx.stop()
"""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Optional, Set


def _sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


class MockReceiver:
    def __init__(self, *, secret: str, default_mode: str = "success"):
        self.secret = secret
        self.default_mode = default_mode
        self.accepted_ids: Set[str] = set()          # effects applied (once)
        self.effect_count: Dict[str, int] = {}       # action_id -> real effects
        self.temp_seen: Set[str] = set()             # for temp_then_success
        self.mode_by_action: Dict[str, str] = {}     # explicit per-action mode
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.port = 0

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/webhook"

    def set_mode(self, action_id: str, mode: str) -> None:
        self.mode_by_action[action_id] = mode

    def start(self) -> str:
        receiver = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                return

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length > 0 else b""
                sig = self.headers.get("X-Aurion-Signature") or ""
                if not hmac.compare_digest(sig, _sign(receiver.secret, body)):
                    return self._json(401, {"ok": False, "permanent": True, "error": "bad_signature"})
                try:
                    payload = json.loads(body.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    return self._json(400, {"ok": False, "permanent": True, "error": "bad_json"})
                action_id = str(payload.get("action_id") or "")
                if not action_id:
                    return self._json(400, {"ok": False, "permanent": True, "error": "missing_action_id"})

                # Idempotency: an already-accepted action is duplicate success,
                # no repeated effect.
                if action_id in receiver.accepted_ids:
                    return self._json(200, {"ok": True, "duplicate": True, "action_id": action_id})

                mode = receiver.mode_by_action.get(action_id, receiver.default_mode)
                if mode == "permanent":
                    return self._json(422, {"ok": False, "permanent": True, "action_id": action_id})
                if mode == "malformed":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b"{ this is : not json")
                    return
                if mode == "timeout":
                    time.sleep(12.0)  # exceeds the client's operational timeout
                    return self._json(200, {"ok": True, "action_id": action_id})
                if mode == "temp_then_success" and action_id not in receiver.temp_seen:
                    receiver.temp_seen.add(action_id)
                    return self._json(503, {"ok": False, "action_id": action_id})

                # success: apply the effect exactly once
                receiver.accepted_ids.add(action_id)
                receiver.effect_count[action_id] = receiver.effect_count.get(action_id, 0) + 1
                return self._json(200, {"ok": True, "action_id": action_id})

            def _json(self, code, obj):
                b = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
