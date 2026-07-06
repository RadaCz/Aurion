from __future__ import annotations

from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.demo_seed import seed_demo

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


def test_tile_explain_off_tile_offers_only_travel_v1(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = str(tmp_path / "w")
    Path(wd).mkdir(parents=True, exist_ok=True)
    init_workdir(wd, seed=1, season_length_ticks=30)
    seed_demo(wd)

    pid = "tg_1"

    # Force player to be off the requested tile.
    _set_player_xy(wd, pid, 0, 0)
    run_tick(wd, contract_path="game/CANON_GAME_CORE.md")

    with start_game_api_server(workdir=wd) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            f"/api/game/map/tile_explain?player_id={pid}&x=1&y=0",
        )
        assert st == 200

        actions = obj.get("actions")
        assert isinstance(actions, list)
        assert len(actions) == 1
        assert actions[0] == "travel_here"

        forbidden = {"scan", "dungeon_enter", "dungeon_run", "expedition_start", "expedition_choose", "raid", "attack_npc"}
        assert not any(a in forbidden for a in actions)

        notes = obj.get("notes")
        assert isinstance(notes, list)
        assert "requires_location" in notes
