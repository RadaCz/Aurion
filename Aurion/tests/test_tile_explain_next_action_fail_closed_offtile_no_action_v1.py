from __future__ import annotations

from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _set_player_state(workdir: str, player_id: str, *, x: int, y: int, scanned_tiles: list[str], travel_active: bool) -> None:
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
    st["scanned_tiles"] = [str(t) for t in scanned_tiles]
    # Force a travel-in-progress state so off-tile actions are empty (fail-closed case).
    st["travel"] = {"active": bool(travel_active), "to": {"x": int(x), "y": int(y)}, "arrive_tick": 999}
    p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")


def test_tile_explain_next_action_fail_closed_offtile_no_action_v1(tmp_path: Path, monkeypatch) -> None:
    """Off-tile with travel already active: actions empty -> next_action must be fail-closed."""

    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = str(tmp_path / "w")
    Path(wd).mkdir(parents=True, exist_ok=True)
    init_workdir(wd, seed=1, season_length_ticks=30)
    seed_demo(wd)

    pid = "tg_1"
    # Run one tick to ensure baseline state is present.
    run_tick(wd, contract_path="game/CANON_GAME_CORE.md")
    # Then force a travel-in-progress state: off-tile should not offer 'travel_here'.
    _set_player_state(wd, pid, x=0, y=0, scanned_tiles=[], travel_active=True)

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
        assert len(actions) == 0

        na = obj.get("next_action")
        assert isinstance(na, dict)
        assert na.get("schema") == "tile_next_action_v1"
        assert isinstance(na.get("human_hint"), str) and str(na.get("human_hint") or "")
        assert bool(na.get("can_start")) is False
        assert na.get("cta") is None
