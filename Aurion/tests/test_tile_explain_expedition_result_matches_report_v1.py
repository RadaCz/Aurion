from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_tile_explain_expedition_result_matches_report_v1(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=50)
    seed_demo(str(wd))

    pid = "tg_1"
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    players = _load_json(wd / "players.json")
    p = ((players.get("players") or {}).get(pid) or {})
    x = int(p.get("x") or 0)
    y = int(p.get("y") or 0)

    # Start expedition on the tile the player is physically on.
    write_command(str(wd), pid, "EXPEDITION_START", {"x": x, "y": y}, client_request_id="e_start")
    run(str(wd), contract_path=contract, ticks=1)

    # Get session_id from player state.
    players = _load_json(wd / "players.json")
    ex = (((players.get("players") or {}).get(pid) or {}).get("expedition") or {})
    sid = str(ex.get("session_id") or "")
    assert sid

    # Choose a deterministic choice.
    choice = "A"
    write_command(str(wd), pid, "EXPEDITION_CHOOSE", {"session_id": sid, "choice": choice}, client_request_id="e_choose")

    # Advance enough ticks for ARRIVED+RESOLVED.
    run(str(wd), contract_path=contract, ticks=12)

    rep_path = wd / "reports" / f"expedition_choice_{sid}_{choice}.json"
    assert rep_path.exists(), "expected expedition choice report"
    rep = _load_json(rep_path)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            f"/api/game/map/tile_explain?player_id={pid}&x={x}&y={y}",
        )
        assert st == 200
        er = obj.get("expedition_result")
        assert isinstance(er, dict)

        # Endpoint must reflect report subset (read-only).
        assert er.get("choice") == choice
        assert er.get("kind") == rep.get("kind")
        assert er.get("tick") == rep.get("tick")
        assert er.get("human_hint") == rep.get("human_hint")
        assert er.get("effects") == rep.get("effects")
        assert er.get("minted") == rep.get("minted")
        assert er.get("burned") == rep.get("burned")
