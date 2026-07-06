from __future__ import annotations

from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _prepare(workdir: Path, *, player_id: str) -> None:
    import json

    init_workdir(str(workdir), seed=1, season_length_ticks=30)
    seed_demo(str(workdir))
    p = workdir / "players.json"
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
    # Off-tile request: player at (0,0)
    st["x"] = 0
    st["y"] = 0
    p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")
    run_tick(str(workdir), contract_path="game/CANON_GAME_CORE.md")


def _fetch_next_action(workdir: Path, *, player_id: str, x: int, y: int) -> dict:
    with start_game_api_server(workdir=str(workdir)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            f"/api/game/map/tile_explain?player_id={player_id}&x={int(x)}&y={int(y)}",
        )
        assert st == 200
        na = obj.get("next_action")
        assert isinstance(na, dict)
        return na


def test_next_action_deterministic_offtile_v1(tmp_path: Path, monkeypatch) -> None:
    """Determinism: same seed + same ticks -> identical next_action payload."""

    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    w1 = tmp_path / "w1"
    w2 = tmp_path / "w2"
    w1.mkdir(parents=True)
    w2.mkdir(parents=True)

    pid = "tg_1"
    _prepare(w1, player_id=pid)
    _prepare(w2, player_id=pid)

    na1 = _fetch_next_action(w1, player_id=pid, x=1, y=0)
    na2 = _fetch_next_action(w2, player_id=pid, x=1, y=0)
    assert na1 == na2
