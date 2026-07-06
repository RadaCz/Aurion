from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.demo_seed import seed_demo


def _append_jsonl(p: Path, obj: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def _read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _send_cmd(workdir: str, cmd: dict) -> None:
    w = _read_json(Path(workdir) / "world.json")
    cur = int((w.get("tick") if isinstance(w, dict) else 0) or 0)
    cmd["tick"] = cur
    _append_jsonl(Path(workdir) / "commands.jsonl", cmd)


def _run_ticks(workdir: str, n: int) -> None:
    for _ in range(n):
        run_tick(workdir, contract_path="game/CANON_GAME_CORE.md")


def test_travel_arrival_updates_players_xy_and_writes_arrived_report(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd, seed=1, season_length_ticks=80)
    seed_demo(wd)
    _run_ticks(wd, 1)

    # From demo seed, tg_1 starts at (0,0). Move to (1,0) (dist=1, base travel=3).
    _send_cmd(wd, {"id": "t1", "type": "TRAVEL_START", "player_id": "tg_1", "client_request_id": "t0", "payload": {"to_x": 1, "to_y": 0}})
    _run_ticks(wd, 1)  # start applied

    # Arrive at tick + 3. Run enough ticks to pass arrival.
    _run_ticks(wd, 5)

    players = _read_json(Path(wd) / "players.json")
    p = (players.get("players") or {}).get("tg_1") or {}
    assert int(p.get("x") or 0) == 1
    assert int(p.get("y") or 0) == 0

    reps = sorted((Path(wd) / "reports").glob("travel_arrived_*.json"))
    assert reps, "expected travel_arrived report"
