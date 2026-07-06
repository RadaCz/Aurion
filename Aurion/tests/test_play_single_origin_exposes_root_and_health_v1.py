from __future__ import annotations

from pathlib import Path

from game.mvp.tick_runner import init_workdir

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json, http_text


def test_game_api_serves_root_ui_and_health(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    web_root = str((Path(__file__).resolve().parents[1] / "clients" / "game_api" / "web_ui").resolve())
    with start_game_api_server(workdir=str(wd), web_root=web_root) as (_httpd, port):
        st_root, txt, hdrs = http_text("127.0.0.1", port, "GET", "/")
        assert st_root == 200
        ctype = str(hdrs.get("content-type") or "")
        assert "text/html" in ctype or "text/plain" in ctype
        # Minimal sanity: looks like HTML.
        low = txt[:400].lower()
        assert ("<html" in low) or ("<!doctype" in low)

        st, obj, _hdrs = http_json("127.0.0.1", port, "GET", "/api/health")
        assert st == 200
        if isinstance(obj, dict) and "ok" in obj:
            assert obj.get("ok") is True
        else:
            assert isinstance(obj, dict)
            assert str(obj.get("status") or "") == "ok"
