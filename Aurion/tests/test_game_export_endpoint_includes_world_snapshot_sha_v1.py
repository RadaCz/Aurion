from __future__ import annotations

import hashlib
import json
from pathlib import Path

from tests._helpers.http_client import http_request


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def test_game_export_endpoint_includes_world_snapshot_sha_v1(tmp_path: Path, start_game_api_server) -> None:
    workdir = tmp_path / "work"
    workdir.mkdir(parents=True, exist_ok=True)

    httpd, port = start_game_api_server(str(workdir))
    try:
        path = "/api/game/export?stage=MVP_READY&latest=1"
        st1, b1, _h1 = http_request("127.0.0.1", port, "GET", path, timeout_seconds=10)
        st2, b2, _h2 = http_request("127.0.0.1", port, "GET", path, timeout_seconds=10)

        assert st1 == 200
        assert st2 == 200
        assert b1 == b2

        obj = json.loads(b1.decode("utf-8"))
        assert isinstance(obj, dict)
        assert obj.get("schema") == "game_export_response_v1"
        assert obj.get("stage") == "MVP_READY"

        snapshot_sha = str(obj.get("world_snapshot_sha256") or "")
        assert snapshot_sha

        snapshot_path = workdir / "reports" / "game_world_snapshot.json"
        assert snapshot_path.is_file()
        assert _sha256_file(snapshot_path) == snapshot_sha
    finally:
        httpd.shutdown()
