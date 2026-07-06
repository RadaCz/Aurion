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


def test_game_export_endpoint_idempotent_v1(tmp_path: Path, start_game_api_server) -> None:
    workdir = tmp_path / "work"
    workdir.mkdir(parents=True, exist_ok=True)

    httpd, port = start_game_api_server(str(workdir))
    try:
        path = "/api/game/export?stage=MVP_READY&latest=1"
        st1, b1, _h1 = http_request("127.0.0.1", port, "GET", path, timeout_seconds=10)
        st2, b2, _h2 = http_request("127.0.0.1", port, "GET", path, timeout_seconds=10)

        assert st1 == 200
        assert st2 == 200

        # Idempotence: raw JSON bytes must match.
        assert b1 == b2

        obj = json.loads(b1.decode("utf-8"))
        assert isinstance(obj, dict)
        assert obj.get("schema") == "game_export_response_v1"
        assert obj.get("stage") == "MVP_READY"

        bundle_rel = str(obj.get("bundle_path") or "")
        bundle_sha = str(obj.get("bundle_sha256") or "")
        assert bundle_rel
        assert bundle_sha
        assert "\\" not in bundle_rel
        assert not Path(bundle_rel).is_absolute()

        contract_rel = str(obj.get("contract_path") or "")
        assert contract_rel
        assert "\\" not in contract_rel

        # Bundle sha must match the file on disk.
        bundle_path = workdir / bundle_rel
        assert bundle_path.exists()
        assert _sha256_file(bundle_path) == bundle_sha
    finally:
        httpd.shutdown()
