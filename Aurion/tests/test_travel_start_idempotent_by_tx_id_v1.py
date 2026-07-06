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


def test_travel_start_idempotent_same_client_request_id_no_duplicate_reports(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd, seed=1, season_length_ticks=50)
    seed_demo(wd)  # creates player tg_1 with village v_001
    _run_ticks(wd, 1)

    # Two commands with same client_request_id (engine-level idempotence must hold).
    _send_cmd(wd, {"id": "t1a", "type": "TRAVEL_START", "player_id": "tg_1", "client_request_id": "t0", "payload": {"to_x": 1, "to_y": 0}})
    _send_cmd(wd, {"id": "t1b", "type": "TRAVEL_START", "player_id": "tg_1", "client_request_id": "t0", "payload": {"to_x": 1, "to_y": 0}})
    _run_ticks(wd, 1)

    reps = sorted((Path(wd) / "reports").glob("travel_started_*.json"))
    assert len(reps) == 1, f"expected exactly 1 travel_started report, got {len(reps)}"

    players = _read_json(Path(wd) / "players.json")
    p = (players.get("players") or {}).get("tg_1") or {}
    tr = p.get("travel") or {}
    assert tr.get("active") is True
