from __future__ import annotations

import http.client
from pathlib import Path

from tests._helpers.game_api_server import start_game_api_server


def _http_get_text(*, port: int, path: str) -> tuple[int, str]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", errors="replace")
        return int(resp.status), body
    finally:
        conn.close()


def test_portal_static_pages_smoke_v1(tmp_path: Path) -> None:
    """Portal pages must be served as static HTML without external deps."""

    repo_root = Path(__file__).resolve().parents[1]
    web_root = repo_root / "aurion_web"
    assert web_root.is_dir()

    wd = tmp_path / "work"
    wd.mkdir(parents=True, exist_ok=True)

    with start_game_api_server(workdir=str(wd), web_root=str(web_root)) as (_httpd, port):
        pages = [
            "/",
            "/index.html",
            "/game/index.html",
            "/studio/index.html",
            "/status/index.html",
            "/governance/index.html",
        ]

        for p in pages:
            status, body = _http_get_text(port=port, path=p)
            assert status == 200, f"path={p} status={status}"
            assert "<html" in body.lower(), f"path={p} missing html"
            # Strict CSP blocks these; portal must not rely on them.
            assert "fonts.googleapis.com" not in body
            assert "fonts.gstatic.com" not in body


def test_portal_index_links_present_v1(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    web_root = repo_root / "aurion_web"

    wd = tmp_path / "work"
    wd.mkdir(parents=True, exist_ok=True)

    with start_game_api_server(workdir=str(wd), web_root=str(web_root)) as (_httpd, port):
        status, body = _http_get_text(port=port, path="/index.html")
        assert status == 200
        # Ensure the portal continues to link the three pillars.
        assert "/game/" in body
        assert "/studio/" in body
        assert "/status/" in body
        assert "/governance/" in body
