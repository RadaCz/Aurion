"""P0-2: shared-session Origin allowlist for LAN / tunnel play.

The write guard must let a configured public origin (ngrok/LAN) through so shared
links can actually play, while still rejecting arbitrary origins (no wildcard).
"""

from __future__ import annotations

import http.client
import json

import pytest

from game.mvp.tick_runner import init_workdir

from clients.game_api.web_cors_v1 import compute_web_cors_origins, normalize_origin
from tests._helpers.game_api_server import start_game_api_server

pytestmark = [pytest.mark.api]

_NGROK = "https://demo-sub.ngrok-free.dev"
_EVIL = "https://evil.example.com"


def test_compute_web_cors_origins_includes_public_base_and_excludes_others() -> None:
    origins = compute_web_cors_origins(base=_NGROK + "/play.html", serve_port=8080)
    assert _NGROK in origins, "public tunnel origin must be allowlisted"
    assert "http://127.0.0.1:8080" in origins, "canonical local play origin must remain"
    assert _EVIL not in origins
    assert "*" not in origins, "must never open a wildcard"


def test_normalize_origin_strips_path_and_defaults_scheme() -> None:
    assert normalize_origin("https://s.ngrok-free.dev/play.html?x=1") == "https://s.ngrok-free.dev"
    assert normalize_origin("192.168.1.50:8080") == "http://192.168.1.50:8080"
    assert normalize_origin("") == ""


def test_serve_and_smoke_wires_public_base_into_cors_env() -> None:
    from tools.serve_and_smoke_v1 import configure_public_cors

    # Fresh env (no operator override): base must be wired in.
    env = {}
    origins = configure_public_cors(_NGROK, 8080, env=env)
    assert _NGROK in origins
    assert _NGROK in env["AURION_WEB_CORS_ORIGINS"].split(",")

    # Operator override always wins (not clobbered).
    env2 = {"AURION_WEB_CORS_ORIGINS": "https://custom.example"}
    origins2 = configure_public_cors(_NGROK, 8080, env=env2)
    assert env2["AURION_WEB_CORS_ORIGINS"] == "https://custom.example"
    assert origins2 == ["https://custom.example"]


def _post(host, port, path, body, origin):
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        headers = {"content-type": "application/json"}
        if origin is not None:
            headers["Origin"] = origin
        conn.request("POST", path, body=json.dumps(body), headers=headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", "replace")
        try:
            j = json.loads(raw)
        except ValueError:
            j = {}
        return resp.status, j
    finally:
        conn.close()


def _is_bad_origin(status, j) -> bool:
    return status == 403 and str(j.get("error") or "") == "bad_origin"


def test_write_guard_respects_configured_origins(tmp_path, monkeypatch) -> None:
    """Configured ngrok origin passes; evil origin is rejected; local tools work."""
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_WEB_CORS_ORIGINS", ",".join(compute_web_cors_origins(base=_NGROK, serve_port=8080)))

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        body = {"player_id": "guest_000001", "type": "NOOP_PING",
                "payload": {}, "client_request_id": "cors_probe_1"}

        # Configured tunnel origin: must NOT be blocked by the origin guard.
        st, j = _post("127.0.0.1", port, "/api/game/command", body, _NGROK)
        assert not _is_bad_origin(st, j), f"configured ngrok origin wrongly blocked: {st} {j}"

        # Evil origin: must be rejected with a human-readable reason.
        st, j = _post("127.0.0.1", port, "/api/game/command", body, _EVIL)
        assert _is_bad_origin(st, j), f"evil origin should be blocked: {st} {j}"
        assert str(j.get("reason_text") or ""), "bad_origin must carry a human-readable reason_text"

        # No Origin (server-side tools / curl): guard must not block.
        st, j = _post("127.0.0.1", port, "/api/game/command", body, None)
        assert not _is_bad_origin(st, j), f"missing Origin wrongly blocked: {st} {j}"

        # Quest claim shares the same guard.
        claim = {"player_id": "guest_000001", "quest_id": "t1_first_build",
                 "client_request_id": "cors_probe_claim"}
        st, j = _post("127.0.0.1", port, "/api/game/quests/claim", claim, _EVIL)
        assert _is_bad_origin(st, j), f"quest claim evil origin should be blocked: {st} {j}"
        st, j = _post("127.0.0.1", port, "/api/game/quests/claim", claim, _NGROK)
        assert not _is_bad_origin(st, j), f"quest claim configured origin wrongly blocked: {st} {j}"
