"""POST /auth/register (A1.1 P0.4): the HTTP layer defers to
studio.auth.register_user — bootstrap admin, invite enforcement, stable
reasons, no exception text."""

from __future__ import annotations

import json
import os
import socket
import tempfile
import threading
from urllib.parse import urlsplit

import pytest

from studio.http_api import serve
from tests._helpers.http_client import http_json_url, http_request

pytestmark = [pytest.mark.api, pytest.mark.studio]


def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def _post(url, body):
    u = urlsplit(url)
    path = u.path or "/"
    if u.query:
        path += "?" + u.query
    st, raw, _ = http_request(
        str(u.hostname), int(u.port or 80), "POST", path,
        body=body, headers={"Content-Type": "application/json"},
        timeout_seconds=30,
    )
    return st, raw


def _jpost(url, body):
    st, raw = _post(url, body)
    return st, json.loads(raw.decode("utf-8")), raw.decode("utf-8", errors="replace")


@pytest.fixture()
def register_server():
    with tempfile.TemporaryDirectory() as wd:
        os.makedirs(os.path.join(wd, "_auth"), exist_ok=True)
        with open(os.path.join(wd, "_auth", "users.json"), "w", encoding="utf-8") as f:
            f.write('{"users": {}}')
        with open(os.path.join(wd, "_auth", "invite_code.txt"), "w", encoding="utf-8") as f:
            f.write("INVITE-XYZ\n")
        port = _free_port()
        threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        assert _post(f"{base}/auth/login", {})[0] in (400, 401)
        yield base


def test_register_contract(register_server):
    base = register_server
    bodies = []

    # 1) bootstrap: first user becomes admin, no invite needed
    st, j, raw = _jpost(f"{base}/auth/register", {"user_id": "first", "password": "pw1"})
    bodies.append(raw)
    assert st == 200 and j["status"] == "ok", j
    assert j["user"]["roles"] == ["admin", "user"]
    assert j["token"]

    # token works against the API
    st, who, _ = http_json_url(
        f"{base}/auth/whoami", "GET",
        headers={"Authorization": "Bearer " + j["token"]},
        timeout_seconds=10,
    )
    assert st == 200
    assert who.get("user_id") == "first"

    # 2) second user without the configured invite -> 403 stable reason
    st, j, raw = _jpost(f"{base}/auth/register", {"user_id": "second", "password": "pw2"})
    bodies.append(raw)
    assert st == 403 and j == {"status": "fail", "reason": "invalid_invite_code"}

    # 3) correct invite -> 200, plain user role (authority: studio.auth)
    st, j, raw = _jpost(
        f"{base}/auth/register",
        {"user_id": "second", "password": "pw2", "invite_code": "INVITE-XYZ"},
    )
    bodies.append(raw)
    assert st == 200 and j["user"]["roles"] == ["user"], j

    # 4) duplicate user -> stable 400
    st, j, raw = _jpost(
        f"{base}/auth/register",
        {"user_id": "second", "password": "pw2", "invite_code": "INVITE-XYZ"},
    )
    bodies.append(raw)
    assert st == 400 and j == {"status": "fail", "reason": "user_exists"}

    # 5) missing credentials -> stable 400
    st, j, raw = _jpost(f"{base}/auth/register", {"user_id": "x"})
    bodies.append(raw)
    assert st == 400 and j["reason"] == "missing_credentials"

    # no exception text in any response
    for b in bodies:
        assert "Traceback" not in b and "keyword argument" not in b and ".py" not in b, b
