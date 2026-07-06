from __future__ import annotations

from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _set_player_xy(workdir: str, player_id: str, x: int, y: int) -> None:
    import json

    p = Path(workdir) / "players.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc.setdefault("players", {})
    ps = doc["players"]
    if not isinstance(ps, dict):
        ps = {}
        doc["players"] = ps
    st = ps.get(player_id)
    if not isinstance(st, dict):
        st = {"name": player_id}
        ps[player_id] = st
    st["x"] = int(x)
    st["y"] = int(y)
    p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")


def test_tile_explain_next_action_wait_when_travel_active_v1(tmp_path: Path, monkeypatch) -> None:
    """When travel is active, tile_explain.next_action must be Wait (fail-closed)."""

    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = str(tmp_path / "w")
    Path(wd).mkdir(parents=True, exist_ok=True)
    init_workdir(wd, seed=1, season_length_ticks=30)
    seed_demo(wd)

    pid = "p1"
    _set_player_xy(wd, pid, 0, 0)
    run_tick(wd, contract_path="game/CANON_GAME_CORE.md")

    # Start travel to (1,0) and process one tick so travel becomes active.
    write_command(wd, player_id=pid, command_type="TRAVEL_START", payload={"to_x": 1, "to_y": 0}, client_request_id="t_travel_1")
    run_tick(wd, contract_path="game/CANON_GAME_CORE.md")

    # Ask tile_explain during active travel: next_action must be Wait with no CTA.
    with start_game_api_server(workdir=wd) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            f"/api/game/map/tile_explain?player_id={pid}&x=1&y=0",
        )
        assert st == 200
        na = obj.get("next_action")
        assert isinstance(na, dict)
        assert na.get("schema") == "tile_next_action_v1"
        assert str(na.get("title") or "") == "Wait"
        assert isinstance(na.get("human_hint"), str) and str(na.get("human_hint") or "")
        assert bool(na.get("can_start")) is False
        assert na.get("cta") is None
