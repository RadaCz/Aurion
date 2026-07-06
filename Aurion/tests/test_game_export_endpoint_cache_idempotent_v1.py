import json
from pathlib import Path

import pytest

from aurion_core.canonical_json import canonical_dumps
from tests._helpers.http_client import http_request


@pytest.mark.t0
def test_game_export_endpoint_cache_is_idempotent(tmp_path: Path, start_game_api_server) -> None:
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    httpd, port = start_game_api_server(str(work_root))

    path = "/api/game/export?latest=1"
    try:
        status1, body1, _h1 = http_request("127.0.0.1", port, "GET", path, timeout_seconds=10)
        status2, body2, _h2 = http_request("127.0.0.1", port, "GET", path, timeout_seconds=10)
    finally:
        httpd.shutdown()

    assert status1 == 200
    assert status2 == 200
    assert body1 == body2

    obj = json.loads(body1.decode("utf-8"))
    assert isinstance(obj, dict)
    bundle_sha1 = str(obj.get("bundle_sha256") or "")
    bundle_path = str(obj.get("bundle_path") or "")
    assert len(bundle_sha1) == 64
    assert bundle_path == "exports/game_mvp_v1.zip"

    cache_path = work_root / ".aurion" / "status" / "game_export_cache.json"
    assert cache_path.exists() and cache_path.is_file()
    cache_obj = json.loads(cache_path.read_text(encoding="utf-8"))
    assert isinstance(cache_obj, dict)
    # Canonical JSON (sort_keys etc.)
    assert cache_path.read_text(encoding="utf-8") == canonical_dumps(cache_obj)

    # Cache must reflect endpoint SHA.
    exports = cache_obj.get("exports")
    assert isinstance(exports, dict)
    stage = exports.get("MVP_READY")
    assert isinstance(stage, dict)
    assert str(stage.get("bundle_sha256") or "") == bundle_sha1