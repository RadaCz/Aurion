from __future__ import annotations

import http.client
import json
from pathlib import Path
from typing import Any, Dict, Tuple

import pytest

from tests._helpers.game_api_server import run_game_api_server


def _http_get_json(host: str, port: int, path: str) -> Tuple[int, Dict[str, Any]]:
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        raw = resp.read()
        data: Dict[str, Any] = {}
        if raw:
            data = json.loads(raw.decode("utf-8"))
        return resp.status, data
    finally:
        conn.close()


def _http_post_json(host: str, port: int, path: str, payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    body = json.dumps(payload).encode("utf-8")
    conn = http.client.HTTPConnection(host, port, timeout=10)
    try:
        conn.request(
            "POST",
            path,
            body=body,
            headers={"Content-Type": "application/json", "Content-Length": str(len(body))},
        )
        resp = conn.getresponse()
        raw = resp.read()
        data: Dict[str, Any] = {}
        if raw:
            data = json.loads(raw.decode("utf-8"))
        return resp.status, data
    finally:
        conn.close()


def _http_get_text(host: str, port: int, path: str) -> Tuple[int, str]:
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, raw.decode("utf-8", errors="replace")
    finally:
        conn.close()


@pytest.mark.slow_io
def test_ui_playwright_smoke_guest_start_sets_player_id_v1(tmp_path: Path) -> None:
    """UI smoke (no browser): enforce the launcher+API contract.

    Contract we enforce:
      1) server boots and /api/health is 200
      2) launcher HTML contains required anchors (Start Guest + Primary Action)
      3) guest launcher JS contains the expected localStorage keys
      4) /api/game/session/start works and returns (player_id, session_token)
    """
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    with run_game_api_server(work_root=work_root) as srv:
        host, port = srv.host, srv.port

        # 1) health
        st, health = _http_get_json(host, port, "/api/health")
        assert st == 200
        # Older builds used {"ok": true}; current health uses {"status": "ok"}.
        assert (health.get("ok") is True) or (health.get("status") == "ok")

        # 2) launcher HTML anchors
        st, html = _http_get_text(host, port, "/game/index.html")
        assert st == 200
        assert "id=\"btnStartGuest\"" in html
        assert "id=\"btnPrimaryAction\"" in html

        # 3) guest JS contract: must write the keys that the UI expects.
        st, guest_js = _http_get_text(host, port, "/game/ui/launcher_guest.js")
        assert st == 200
        assert "aurion_session_token" in guest_js
        assert ("aurion_dev_player_id" in guest_js) or ("aurion.last_player_id" in guest_js)

        # 4) API session start must return tokens.
        st, sess = _http_post_json(host, port, "/api/game/session/start", {"client": "ui-smoke"})
        assert st == 200
        assert sess.get("ok") is True
        pid = sess.get("player_id")
        tok = sess.get("session_token")
        assert isinstance(pid, str) and len(pid) > 0
        assert isinstance(tok, str) and len(tok) > 0
