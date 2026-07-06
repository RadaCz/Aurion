"""BLOK F gate: the local dry-run proxy routes like the canonical Caddyfile.

Pure unit test of the routing contract (no sockets): /game and /studio are
prefix-stripped, /api keeps its prefix, everything else is portal.
"""

from __future__ import annotations

import http.client
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

pytestmark = [pytest.mark.gate, pytest.mark.contract]


def test_local_reverse_proxy_route_contract() -> None:
    from tools.local_reverse_proxy_v1 import GAME, PORTAL, STUDIO, route

    # /api: prefix KEPT, goes to Game.
    assert route("/api/health") == (GAME, "/api/health")
    assert route("/api/ops/outbox_since?cursor=0") == (GAME, "/api/ops/outbox_since?cursor=0")

    # /game: prefix STRIPPED, goes to Game.
    assert route("/game") == (GAME, "/")
    assert route("/game/") == (GAME, "/")
    assert route("/game/phaser_game.html") == (GAME, "/phaser_game.html")

    # /studio: prefix STRIPPED, goes to Studio.
    assert route("/studio") == (STUDIO, "/")
    assert route("/studio/health") == (STUDIO, "/health")
    assert route("/studio/catalog?v=1") == (STUDIO, "/catalog?v=1")
    # Studio's internal order route double-prefix collapses back correctly.
    assert route("/studio/studio/order/create") == (STUDIO, "/studio/order/create")

    # Portal / static surfaces.
    assert route("/") == (PORTAL, "/")
    assert route("/status") == (PORTAL, "/status")
    assert route("/proofs") == (PORTAL, "/proofs")


def test_proxy_preserves_public_host_for_studio_origin_guard() -> None:
    from tools.local_reverse_proxy_v1 import ProxyHTTPServer, _make_handler

    captured = {}

    class Upstream(BaseHTTPRequestHandler):
        def do_POST(self):
            captured.update({k.lower(): v for k, v in self.headers.items()})
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(length)
            body = b'{}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            return

    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    proxy = ProxyHTTPServer(
        ("127.0.0.1", 0),
        _make_handler(upstream.server_address, upstream.server_address, None),
    )
    threads = [
        threading.Thread(target=upstream.serve_forever, daemon=True),
        threading.Thread(target=proxy.serve_forever, daemon=True),
    ]
    for thread in threads:
        thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", proxy.server_address[1], timeout=5)
        conn.request(
            "POST",
            "/studio/agent/operator/orders/local/o1/approve",
            body=b"{}",
            headers={
                "Content-Type": "application/json",
                "Host": "pilot.ngrok-free.dev",
                "Origin": "https://pilot.ngrok-free.dev",
                "X-Forwarded-Proto": "https",
            },
        )
        response = conn.getresponse()
        response.read()
        conn.close()
        assert response.status == 200
        assert captured["host"] == "pilot.ngrok-free.dev"
        assert captured["origin"] == "https://pilot.ngrok-free.dev"
        assert captured["x-forwarded-host"] == "pilot.ngrok-free.dev"
        assert captured["x-forwarded-proto"] == "https"
    finally:
        proxy.shutdown()
        upstream.shutdown()
        proxy.server_close()
        upstream.server_close()
