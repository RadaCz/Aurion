import hashlib
import http.client
import json
from pathlib import Path

import pytest

from tests._helpers.game_api_server import start_game_api_server


def _sha256_path(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _http_get_json(*, host: str, port: int, path: str) -> bytes:
    # A cold export builds several deterministic artifacts. Under xdist on
    # Windows that can exceed five seconds even though the endpoint is healthy.
    conn = http.client.HTTPConnection(host, port, timeout=30)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read()
    finally:
        conn.close()
    assert resp.status == 200
    return body


@pytest.mark.t0
def test_game_export_endpoint_sha_fields_point_to_payload_v1(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"
    (work_root / ".aurion" / "status").mkdir(parents=True)

    with start_game_api_server(workdir=str(work_root)) as (_httpd, port):
        body1 = _http_get_json(
            host="127.0.0.1",
            port=port,
            path="/api/game/export?stage=MVP_READY&latest=1",
        )
        body2 = _http_get_json(
            host="127.0.0.1",
            port=port,
            path="/api/game/export?stage=MVP_READY&latest=1",
        )

    assert body1 == body2

    obj = json.loads(body1.decode("utf-8"))

    # These sha fields must point to payload artifacts (not reports).
    payloads = {
        "battle_replays_sha256": work_root / "game" / "out" / "artifacts" / "battle_replays.json",
        "economy_ledger_sha256": work_root / "game" / "out" / "artifacts" / "economy_ledger.json",
        "map_tiles_sha256": work_root / "game" / "out" / "artifacts" / "map_tiles.json",
    }
    for field, path in payloads.items():
        assert path.exists(), str(path)
        assert obj.get(field) == _sha256_path(path)
