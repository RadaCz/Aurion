from __future__ import annotations

import json
from pathlib import Path

from tests._helpers.http_client import http_request


def test_game_export_endpoint_rejects_repo_root_work_root_v1(start_game_api_server) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    workdir = repo_root / "_tmp_work"
    if not workdir.exists():
        workdir.mkdir(parents=True, exist_ok=True)

    httpd, port = start_game_api_server(str(workdir))
    try:
        path = "/api/game/export?stage=MVP_READY&latest=1"
        st, body, _hdrs = http_request("127.0.0.1", port, "GET", path, timeout_seconds=10)
        assert st == 400
        assert isinstance(body, (bytes, bytearray))
        obj = json.loads(body.decode("utf-8"))
        assert obj.get("ok") is False
        assert obj.get("reason") == "work_root_inside_repo_root"
        assert isinstance(obj.get("work_root"), str) and obj.get("work_root")
        assert isinstance(obj.get("repo_root"), str) and obj.get("repo_root")
    finally:
        httpd.shutdown()
