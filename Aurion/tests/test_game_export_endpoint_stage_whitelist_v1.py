import json
from pathlib import Path

import pytest

from tests._helpers.http_client import http_request


@pytest.mark.t0
def test_game_export_endpoint_stage_whitelist_enforced(tmp_path: Path, start_game_api_server) -> None:
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    httpd, port = start_game_api_server(str(work_root))

    # Forbidden stage must hard-fail with deterministic bytes.
    path = "/api/game/export?stage=HACK_STAGE&latest=1"
    try:
        status1, body1, _h1 = http_request("127.0.0.1", port, "GET", path, timeout_seconds=10)
        status2, body2, _h2 = http_request("127.0.0.1", port, "GET", path, timeout_seconds=10)
    finally:
        httpd.shutdown()

    assert status1 == 400
    assert status2 == 400
    assert body1 == body2

    obj = json.loads(body1.decode("utf-8"))
    assert isinstance(obj, dict)
    code = obj.get("code")
    assert isinstance(code, str) and code
    assert code == "game_export_stage_not_allowed"
