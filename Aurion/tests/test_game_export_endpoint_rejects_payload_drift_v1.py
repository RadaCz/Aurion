from __future__ import annotations

import http.client
import json
from pathlib import Path

import pytest

from tests._helpers.game_api_server import start_game_api_server


def _http_get_raw(*, host: str, port: int, path: str) -> tuple[int, bytes]:
    # Export bundle build can exceed 5s under pytest-xdist IO pressure on Windows.
    conn = http.client.HTTPConnection(host, port, timeout=30)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read()
        return int(resp.status), body
    finally:
        conn.close()


@pytest.mark.t0
@pytest.mark.slow_io
@pytest.mark.xdist_group(name="heavy_io")
def test_game_export_endpoint_rejects_payload_drift(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    host = "127.0.0.1"
    with start_game_api_server(workdir=str(work_root), web_root=str(repo_root)) as (_httpd, port):
        # First call should succeed and create payloads.
        status1, body1 = _http_get_raw(host=host, port=port, path="/api/game/export?stage=MVP_READY")
        assert status1 == 200

        payload_path = work_root / "game" / "out" / "artifacts" / "battle_replays.json"
        assert payload_path.exists()
        orig = payload_path.read_bytes()

        # Introduce a drift without updating the artifact index.
        payload_path.write_bytes(orig + b"\n ")

        status2, body2 = _http_get_raw(host=host, port=port, path="/api/game/export?stage=MVP_READY")
        assert status2 == 409
        obj = json.loads(body2.decode("utf-8"))
        assert obj.get("status") == "error"
        assert obj.get("code") == "contract_violation"
        assert obj.get("reason") in {"payload_sha_mismatch", "game_export_cache_mismatch", "artifact_index_mismatch"}

        # Determinism: repeated drift call should return byte-identical error JSON.
        status3, body3 = _http_get_raw(host=host, port=port, path="/api/game/export?stage=MVP_READY")
        assert status3 == 409
        assert body2 == body3
