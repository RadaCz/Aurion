import pytest

pytestmark = [pytest.mark.t1, pytest.mark.smoke, pytest.mark.api]

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

def _read_events_jsonl(workdir: Path) -> list[dict]:
    p = workdir / "events.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        out.append(json.loads(line))
    return out

def test_game_api_expedition_smoke(tmp_path):
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        # need a village first, otherwise expedition is rejected
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={
                "player_id": "alice",
                "type": "FOUND_VILLAGE",
                "payload": {"name": "Alpha"},
                "client_request_id": "t_api_ev_1",
            },
        )
        assert st == 200
        assert obj["status"] == "ok"

    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd2, port2):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port2,
            "POST",
            "/api/game/command",
            body={
                "player_id": "alice",
                "type": "EXPEDITION",
                "payload": {},
                "client_request_id": "t_api_ev_2",
            },
        )
        assert st == 200
        assert obj["status"] == "ok"

    # run tick while server is up, then verify expedition produced event + report
    run_tick(str(wd), contract_path=contract)

    events = _read_events_jsonl(wd)
    assert any(
        e.get("type") == "EXPEDITION_RESOLVED" and e.get("payload", {}).get("player_id") == "alice" for e in events
    )

    with start_game_api_server(workdir=str(wd)) as (_httpd3, port3):
        st, obj, _hdrs = http_json("127.0.0.1", port3, "GET", "/api/game/reports?player_id=alice")
        assert st == 200
        reports = obj.get("reports") or obj.get("items") or []
        assert len(reports) >= 1
