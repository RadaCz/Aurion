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


def test_tile_explain_expedition_result_is_report_backed_v1(tmp_path: Path, monkeypatch) -> None:
    """If the underlying report is missing/corrupt, tile_explain must not compute a result."""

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

    write_command(str(wd), pid, "EXPEDITION_START", {"x": x, "y": y}, client_request_id="e_start")
    run(str(wd), contract_path=contract, ticks=1)

    players = _load_json(wd / "players.json")
    ex = (((players.get("players") or {}).get(pid) or {}).get("expedition") or {})
    sid = str(ex.get("session_id") or "")
    assert sid

    choice = "A"
    write_command(str(wd), pid, "EXPEDITION_CHOOSE", {"session_id": sid, "choice": choice}, client_request_id="e_choose")
    run(str(wd), contract_path=contract, ticks=12)

    rep_path = wd / "reports" / f"expedition_choice_{sid}_{choice}.json"
    assert rep_path.exists()

    # Break the report (simulate missing/corrupt evidence).
    rep_path.write_text("{not-json", encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            f"/api/game/map/tile_explain?player_id={pid}&x={x}&y={y}",
        )
        assert st == 200
        assert obj.get("expedition_result") is None
        notes = obj.get("notes")
        assert isinstance(notes, list)
        assert "expedition_result_unavailable" in notes
