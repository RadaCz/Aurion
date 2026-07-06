"""HTTP integration tests for ops_route extraction."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_request


def _get_json(*, host: str, port: int, path: str) -> tuple[int, dict]:
    status, raw, _hdr = http_request(host, port, "GET", path, timeout_seconds=15)
    body = json.loads(raw.decode("utf-8")) if raw else {}
    return status, body if isinstance(body, dict) else {}


@pytest.mark.api
def test_ops_status_merged_schema_v1(tmp_path: Path) -> None:
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True)
    with start_game_api_server(workdir=str(work_root)) as (_httpd, port):
        host = "127.0.0.1"
        status, body = _get_json(host=host, port=port, path="/api/game/ops/status")
        assert status == 200
        assert body.get("schema") == "ops_status_v1"
        assert body.get("ok") is True
        assert "tick" in body
        assert "market" in body
        assert "dao_proposals_count" in body
        assert "flags" in body


@pytest.mark.api
def test_activity_returns_v1_not_empty_stub(tmp_path: Path) -> None:
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True)
    with start_game_api_server(workdir=str(work_root)) as (_httpd, port):
        host = "127.0.0.1"
        status, body = _get_json(host=host, port=port, path="/api/game/activity?limit=5")
        assert status == 200
        assert body.get("schema") == "activity_v1"
        assert "items" in body


def test_ops_route_module_present() -> None:
    root = Path(__file__).resolve().parents[1]
    src = (root / "clients" / "game_api" / "ops_route.py").read_text(encoding="utf-8")
    assert "handle_ops_get" in src
    assert "/api/game/activity" in src
    assert "/api/game/ops/status" in src
