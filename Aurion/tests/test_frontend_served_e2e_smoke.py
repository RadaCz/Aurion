from __future__ import annotations

from pathlib import Path

import pytest
pytestmark = [pytest.mark.smoke, pytest.mark.t1, pytest.mark.e2e, pytest.mark.api, pytest.mark.ui]

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json, http_text

def test_frontend_is_served_and_points_to_api(tmp_path: Path, monkeypatch) -> None:
    """E2E smoke: backend serves Web UI + API on the same origin (no browser automation).

    This is a shipping-surface test. We do not assert specific UI structure beyond:
    - static HTML is served for key entrypoints
    - shipped HTML references key API routes
    - core API health is reachable from same origin
    """

    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    repo_root = Path(__file__).resolve().parents[1]
    web_root = repo_root / "aurion_web"
    assert web_root.exists()
    assert (web_root / "index.html").exists()

    wd = tmp_path / "wd"
    wd.mkdir()

    with start_game_api_server(workdir=str(wd), web_root=str(web_root)) as (_httpd, port):
        host = "127.0.0.1"

        st, body, _hdrs = http_text(host, port, "GET", "/")
        assert st == 200
        assert "<html" in body.lower()

        # Avoid directory-path semantics: some HTTP handlers treat "/game/" as a directory
        # and may error on Windows. Request the concrete entrypoint instead.
        st3, html, _hdrs = http_text(host, port, "GET", "/game/index.html")
        assert st3 == 200
        assert "/api/game/beta/start" in html

        st4, doc, _hdrs = http_json(host, port, "GET", "/api/game/health")
        assert st4 == 200
        assert isinstance(doc, dict)
        assert "frozen" in doc
        assert isinstance(doc.get("frozen"), bool)
