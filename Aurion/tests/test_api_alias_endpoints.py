import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.slow_io, pytest.mark.api]

from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json, http_text

def _strip_audit_fields(obj):
    """Remove known audit-only / runtime fields for stable comparisons."""
    audit_only = {
        "ts",
        "runtime_ms",
        "host",
        "pid",
        "applied_at",
        "applied_at_utc",
    }
    if isinstance(obj, dict):
        return {k: _strip_audit_fields(v) for k, v in obj.items() if k not in audit_only}
    if isinstance(obj, list):
        return [_strip_audit_fields(v) for v in obj]
    return obj

def test_api_alias_endpoints_smoke(tmp_path, monkeypatch):
    """Compatibility smoke: legacy alias endpoints must behave like canonical ones.

    This test is intentionally minimal: it proves routing compatibility and that
    single-origin static serving works.
    """

    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    repo = Path(__file__).resolve().parents[1]
    web_root = repo / "aurion_web"

    wd = tmp_path / "wd"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd), web_root=str(web_root)) as (_httpd, port):
        host = "127.0.0.1"

        # Aliases (compat): /api/status must exist.
        s1, b1, _ = http_text(host, port, "GET", "/api/status")
        assert s1 == 200
        assert "ok" in b1.lower()

        # Alias and canonical must return identical JSON (ignoring audit drift).
        s1c, j_status, _ = http_json(host, port, "GET", "/api/status")
        s1h, j_health, _ = http_json(host, port, "GET", "/api/health")
        assert s1c == 200
        assert s1h == 200
        assert _strip_audit_fields(j_status) == _strip_audit_fields(j_health)

        # Game alias endpoints must resolve.
        s2, j_state, _ = http_json(host, port, "GET", "/api/game/state?player_id=tg_123")
        assert s2 == 200
        s2c, j_status2, _ = http_json(host, port, "GET", "/api/game/status?player_id=tg_123")
        assert s2c == 200
        assert _strip_audit_fields(j_state) == _strip_audit_fields(j_status2)

        # Root serves index.html in single-origin mode.
        s3, b3, _ = http_text(host, port, "GET", "/")
        assert s3 == 200
        assert "<html" in b3.lower()
