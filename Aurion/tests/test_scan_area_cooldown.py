import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _read_jsonl(path: Path):
    lines = []
    if not path.exists():
        return lines
    for ln in path.read_text("utf-8").splitlines():
        if ln.strip():
            lines.append(json.loads(ln))
    return lines


def test_scan_area_cooldown_rejects_second_scan_same_tick(tmp_path):
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # Register a player (creates a village on next tick)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={
                "player_id": "alice",
                "type": "REGISTER",
                "payload": {"nickname": "Alice", "village_name": "A", "x": 0, "y": 0},
                "client_request_id": "reg1",
            },
        )
        assert st == 200
        assert obj.get("status") == "ok"

    run_tick(str(wd), contract_path=contract)

    # determine actual village coords
    vdoc = json.loads((wd / "villages.json").read_text("utf-8"))
    cx, cy = 0, 0
    for _, vv in (vdoc.get("villages") or {}).items():
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == "alice":
            cx, cy = int(vv.get("x") or 0), int(vv.get("y") or 0)
            break

    # Enqueue two scans in the same tick (second must be rejected by cooldown)
    with start_game_api_server(workdir=str(wd)) as (_httpd2, port2):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port2,
            "POST",
            "/api/game/command",
            body={
                "player_id": "alice",
                "type": "SCAN_AREA",
                "payload": {"x": cx, "y": cy, "radius": 6},
                "client_request_id": "scan1",
            },
        )
        assert st == 200
        assert obj.get("status") == "ok"

        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port2,
            "POST",
            "/api/game/command",
            body={
                "player_id": "alice",
                "type": "SCAN_AREA",
                "payload": {"x": cx, "y": cy, "radius": 6},
                "client_request_id": "scan2",
            },
        )
        assert st == 200
        assert obj.get("status") == "ok"

    run_tick(str(wd), contract_path=contract)

    evs = _read_jsonl(wd / "events.jsonl")
    scanned = [e for e in evs if e.get("type") == "AREA_SCANNED" and (e.get("payload") or {}).get("player_id") == "alice"]
    rej = [e for e in evs if e.get("type") == "COMMAND_REJECTED" and (e.get("payload") or {}).get("player_id") == "alice" and (e.get("payload") or {}).get("reason") == "SCAN_COOLDOWN"]

    assert len(scanned) == 1
    assert len(rej) == 1
