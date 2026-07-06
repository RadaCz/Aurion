import http.client

import pytest

# Boots the HTTP server and performs real OPTIONS requests. Keep this in the E2E smoke lane.
pytestmark = [pytest.mark.smoke, pytest.mark.t1, pytest.mark.api, pytest.mark.determinism]

from game.mvp.tick_runner import init_workdir

from tests._helpers.game_api_server import start_game_api_server

def _options(host: str, port: int, path: str, headers: dict | None = None):
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        h = {}
        if headers:
            h.update(headers)
        conn.request("OPTIONS", path, headers=h)
        resp = conn.getresponse()
        body = resp.read()  # ensure socket is drained
        _ = body  # keep deterministic: no prints
        return resp.status, dict(resp.getheaders())
    finally:
        conn.close()

def test_cors_preflight_includes_required_headers(tmp_path, monkeypatch):
    """Browser CORS preflight must return 204 + allow-* headers when Origin is present.

    This test intentionally sets Origin, because the server only emits CORS headers
    when it considers the request a cross-origin browser call.
    """

    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        # Keep the list short and high-signal: endpoints used by Web UI bootstrap.
        endpoints = [
            "/api/health",
            "/api/game/health",
            "/api/game/beta/start",
            "/api/game/me?player_id=guest_000000",
        ]
        for ep in endpoints:
            st, headers = _options(
                "127.0.0.1",
                port,
                ep,
                headers={
                    # Use a default allowlisted origin (see _cors_allowed_origin()).
                    "Origin": "http://127.0.0.1:8088",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Content-Type",
                },
            )
            assert st == 204

            # Header keys are case-insensitive; normalize to lower.
            h = {str(k).lower(): str(v) for k, v in headers.items()}
            assert "access-control-allow-origin" in h
            assert h["access-control-allow-origin"] in ("*", "http://127.0.0.1:8088")
            assert "access-control-allow-headers" in h
            assert "content-type" in h["access-control-allow-headers"].lower()
            assert "access-control-allow-methods" in h
            assert "options" in h["access-control-allow-methods"].lower()
