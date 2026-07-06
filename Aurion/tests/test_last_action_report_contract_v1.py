"""618 — Last-action report contract.

Verifies:
  1. POST /api/game/command writes workdir/reports/last_action_{player_id}.json
  2. GET  /api/game/last_action_report?player_id=... returns it with required fields
  3. Required fields: action_type, player_id, status, summary
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

pytestmark = [pytest.mark.slow_io]

_PLAYER = "p_lar_618"
_REQUIRED_FIELDS = {"action_type", "player_id", "status", "summary"}


@pytest.fixture(scope="module")
def _game_server(tmp_path_factory):
    from game.mvp.tick_runner import init_workdir

    workdir = tmp_path_factory.mktemp("lar618_wd")
    init_workdir(str(workdir), seed=1, season_length_ticks=1000)

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        yield port, workdir


def test_command_writes_last_action_file_v1(_game_server) -> None:
    """POST TRAVEL_START creates last_action_{player_id}.json in workdir/reports/."""
    port, workdir = _game_server

    http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
        "client": "lar_test_618", "scan_radius": 2, "version": "v618",
        "player_id": _PLAYER,
    })

    st, obj, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
        "player_id": _PLAYER,
        "type": "TRAVEL_START",
        "payload": {"to_x": 1, "to_y": 1},
        "client_request_id": "lar618_travel_001",
    })
    assert st == 200, f"TRAVEL_START returned {st}: {obj}"

    lar_path = workdir / "reports" / f"last_action_{_PLAYER}.json"
    assert lar_path.exists(), "last_action file not written after command"

    raw = json.loads(lar_path.read_text(encoding="utf-8"))
    missing = _REQUIRED_FIELDS - set(raw.keys())
    assert not missing, f"last_action file missing fields: {missing}"
    for field in ("tick", "reason_code", "next_hint", "state_delta"):
        assert field in raw, f"last_action file missing UX field: {field}"


def test_get_last_action_report_endpoint_v1(_game_server) -> None:
    """GET /api/game/last_action_report returns report with required fields."""
    port, workdir = _game_server

    lar_path = workdir / "reports" / f"last_action_{_PLAYER}.json"
    if not lar_path.exists():
        lar_path.parent.mkdir(parents=True, exist_ok=True)
        lar_path.write_text(
            json.dumps({
                "action_type": "TRAVEL_START",
                "player_id": _PLAYER,
                "status": "ok",
                "summary": "TRAVEL_START submitted",
                "ok": True,
                "tick": 0,
            }, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    st, obj, _ = http_json("127.0.0.1", port, "GET", f"/api/game/last_action_report?player_id={_PLAYER}")
    assert st == 200, f"last_action_report returned {st}: {obj}"
    assert isinstance(obj, dict), f"expected dict, got {type(obj)}"

    missing = _REQUIRED_FIELDS - set(obj.keys())
    assert not missing, f"response missing required fields: {missing}"


def test_get_last_action_report_missing_player_returns_400_v1(_game_server) -> None:
    """GET /api/game/last_action_report without player_id returns 400."""
    port, _ = _game_server
    st, obj, _ = http_json("127.0.0.1", port, "GET", "/api/game/last_action_report")
    assert st == 400, f"expected 400, got {st}"


def test_get_last_action_report_unknown_player_returns_404_v1(_game_server) -> None:
    """GET /api/game/last_action_report for unknown player returns 404."""
    port, _ = _game_server
    st, obj, _ = http_json("127.0.0.1", port, "GET", "/api/game/last_action_report?player_id=unknown_no_report_player")
    assert st == 404, f"expected 404, got {st}"


def test_get_last_action_report_rejects_invalid_player_id_v1(_game_server) -> None:
    """GET /api/game/last_action_report rejects path-traversal player_id with 400."""
    port, _ = _game_server
    st, obj, _ = http_json("127.0.0.1", port, "GET",
                           "/api/game/last_action_report?player_id=../../escape")
    assert st == 400, f"expected 400 for invalid player_id, got {st}: {obj}"
