"""628 — First 10 Minutes Player Contract: full new-player journey with human text."""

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

_PLAYER = "p_10min_628"
_HUMAN_FIELDS = ("summary", "next_hint", "reason_code", "state_delta")


def test_first_10_minutes_all_checks_pass_v1(tmp_path: Path) -> None:
    """All 13 journey checks pass: bootstrap → profile → village → build → LAR → map → travel → export."""
    from tools.first_10_minutes_player_contract_v1 import run_contract

    doc = run_contract(workdir=tmp_path / "wd", report_path=tmp_path / "10min.json")

    assert (tmp_path / "10min.json").exists()
    assert doc.get("ok") is True, (
        f"First 10 minutes contract failed.\nfailed_checks={doc.get('failed_checks')}\n"
        + "\n".join(f"  {'OK' if c['ok'] else 'FAIL'} {c['name']}: {c['detail']}"
                    for c in doc.get("checks", []))
    )
    assert doc.get("failed_checks") == []


def test_first_10_minutes_report_schema_v1(tmp_path: Path) -> None:
    """Report has correct schema and journey_log."""
    from tools.first_10_minutes_player_contract_v1 import run_contract

    run_contract(workdir=tmp_path / "wd", report_path=tmp_path / "10min.json")

    raw = json.loads((tmp_path / "10min.json").read_text(encoding="utf-8"))
    assert raw.get("schema") == "first_10_minutes_player_contract_v1"
    assert str(raw.get("player_id") or ""), "player_id missing"
    assert isinstance(raw.get("checks"), list) and len(raw["checks"]) >= 12
    assert isinstance(raw.get("journey_log"), list) and len(raw["journey_log"]) >= 8


@pytest.fixture(scope="module")
def _game_server(tmp_path_factory):
    from game.mvp.tick_runner import init_workdir

    workdir = tmp_path_factory.mktemp("10min628_wd")
    init_workdir(str(workdir), seed=1, season_length_ticks=1000)

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        yield port, workdir


def test_last_action_report_has_human_fields_after_command_v1(_game_server) -> None:
    """After TRAVEL_START, last_action_report has summary, next_hint, reason_code, state_delta."""
    port, _ = _game_server

    http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
        "client": "10min_test", "scan_radius": 2, "version": "v628",
        "player_id": _PLAYER,
    })

    st, cmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
        "player_id": _PLAYER,
        "type": "TRAVEL_START",
        "payload": {"to_x": 1, "to_y": 0},
        "client_request_id": "10min_628_travel",
    })
    assert st == 200, f"TRAVEL_START returned {st}: {cmd}"

    st, lar, _ = http_json("127.0.0.1", port, "GET",
                           f"/api/game/last_action_report?player_id={_PLAYER}")
    assert st == 200, f"last_action_report returned {st}"
    assert isinstance(lar, dict)

    for field in _HUMAN_FIELDS:
        assert field in lar, f"last_action_report missing human field: {field!r}"
    assert str(lar.get("summary") or "").strip(), "summary is empty"
    assert str(lar.get("next_hint") or "").strip(), "next_hint is empty"
    assert isinstance(lar.get("state_delta"), dict), "state_delta is not a dict"


def test_village_build_command_accepted_v1(_game_server) -> None:
    """VILLAGE_BUILD_START is accepted (status=ok or ok=True) and writes last_action_report."""
    port, workdir = _game_server
    from game.mvp.tick_runner import run_tick
    from pathlib import Path as _Path

    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    run_tick(str(workdir), contract_path)

    http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
        "client": "10min_build", "scan_radius": 2, "version": "v628",
        "player_id": _PLAYER + "_b",
    })

    _, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
        "client": "10min_build2", "scan_radius": 2, "version": "v628",
        "player_id": _PLAYER + "_b2",
    })
    vid = str((beta or {}).get("village_id") or "v0")
    pid = str((beta or {}).get("player_id") or (_PLAYER + "_b2"))

    st, cmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
        "player_id": pid,
        "type": "VILLAGE_BUILD_START",
        "payload": {"village_id": vid, "building": "farm"},
        "client_request_id": "10min_build_farm",
    })
    assert st == 200, f"VILLAGE_BUILD_START returned {st}: {cmd}"
    accepted = (cmd.get("ok") is True) or (cmd.get("status") == "ok")
    assert accepted, f"VILLAGE_BUILD_START not accepted: {cmd}"
    assert cmd.get("last_action_report_written") is True, "last_action_report_written not True"


def test_profile_shows_registered_after_start_v1(_game_server) -> None:
    """GET /api/game/profile returns registered=True after beta/start + tick."""
    port, workdir = _game_server
    from game.mvp.tick_runner import run_tick

    _, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
        "client": "10min_prof", "scan_radius": 2, "version": "v628",
        "player_id": _PLAYER + "_p",
    })
    pid = str((beta or {}).get("player_id") or (_PLAYER + "_p"))

    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    run_tick(str(workdir), contract_path)

    st, prof, _ = http_json("127.0.0.1", port, "GET",
                            f"/api/game/profile?player_id={pid}")
    assert st == 200, f"profile returned {st}"
    assert isinstance(prof, dict)
    assert prof.get("registered") is True, f"registered not True: {prof}"
