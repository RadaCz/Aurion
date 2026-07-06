from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.demo_seed import seed_demo
from game.world.map_generator import _poi_at


def _append_jsonl(p: Path, obj: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def _read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    out: list[dict] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        out.append(json.loads(line))
    return out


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


def _nearest_dungeon(seed: int = 1, radius: int = 10) -> tuple[int, int]:
    best = None
    best_d = 10**9
    for dx in range(-radius, radius + 1):
        for dy in range(-radius, radius + 1):
            poi = _poi_at(seed, dx, dy)
            if isinstance(poi, dict) and poi.get("type") == "dungeon":
                d = abs(dx) + abs(dy)
                if d < best_d:
                    best_d = d
                    best = (dx, dy)
    assert best is not None, "expected at least one dungeon POI in radius"
    return best


def test_dungeon_enter_requires_player_on_tile(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd, seed=1, season_length_ticks=120)
    seed_demo(wd)
    _run_ticks(wd, 1)

    # Ensure troops exist for squad binding (P34)
    villages_p = Path(wd) / "villages.json"
    vdoc = json.loads(villages_p.read_text(encoding="utf-8"))
    v = vdoc.get("villages", {}).get("v_001")
    assert isinstance(v, dict)
    v.setdefault("troops", {})
    v["troops"]["militia"] = 10
    v["troops"]["archer"] = int(v["troops"].get("archer", 0) or 0)
    villages_p.write_text(json.dumps(vdoc, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")

    # Create hero
    _send_cmd(wd, {"id": "h1", "type": "HERO_CREATE", "player_id": "tg_1", "payload": {"class": "warrior"}})
    _run_ticks(wd, 1)

    dx, dy = _nearest_dungeon(seed=1, radius=10)

    # Attempt dungeon enter while not at location -> must reject with travel gate.
    _send_cmd(wd, {"id":"d1","type":"DUNGEON_ENTER","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","x":dx,"y":dy,"village_id":"v_001","squad":{"militia":1,"archer":0},"tactic":"raid"}})
    _run_ticks(wd, 1)
    evs = _read_jsonl(Path(wd) / "events.jsonl")
    rej = [e for e in evs if e.get("type") == "DUNGEON_REJECTED"]
    assert rej, "expected DUNGEON_REJECTED event"
    assert rej[-1]["payload"]["code"] == "travel_required_not_at_location"

    # Travel to dungeon tile.
    _send_cmd(wd, {"id": "t1", "type": "TRAVEL_START", "player_id": "tg_1", "client_request_id": "t_travel", "payload": {"to_x": int(dx), "to_y": int(dy)}})
    _run_ticks(wd, 1)  # start

    # Run enough ticks to arrive (use SSOT from travel_started report).
    reps = sorted((Path(wd) / "reports").glob("travel_started_*.json"))
    assert reps, "expected travel_started report"
    started = json.loads(reps[-1].read_text(encoding="utf-8"))
    arrive_tick = int(started.get("arrive_tick") or 0)
    cur_tick = int(json.loads((Path(wd) / "world.json").read_text(encoding="utf-8")).get("tick") or 0)
    remaining = max(0, int(arrive_tick) - int(cur_tick) + 2)
    _run_ticks(wd, remaining)

    # Ensure arrival happened (report-driven) before attempting dungeon enter again.
    for _ in range(0, 200):
        reps_arr = sorted((Path(wd) / "reports").glob("travel_arrived_*.json"))
        if reps_arr:
            break
        _run_ticks(wd, 1)
    assert sorted((Path(wd) / "reports").glob("travel_arrived_*.json")), "expected travel_arrived report"
    pdoc = json.loads((Path(wd) / "players.json").read_text(encoding="utf-8"))
    pobj = (pdoc.get("players") or {}).get("tg_1") or {}
    assert [int(pobj.get("x") or 0), int(pobj.get("y") or 0)] == [int(dx), int(dy)]

    # Now dungeon enter should not fail due to travel gate (may still fail due to other rules).
    _send_cmd(wd, {"id":"d2","type":"DUNGEON_ENTER","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","x":dx,"y":dy,"village_id":"v_001","squad":{"militia":1,"archer":0},"tactic":"raid"}})
    _run_ticks(wd, 1)
    evs2 = _read_jsonl(Path(wd) / "events.jsonl")
    dun_events = [e for e in evs2 if e.get("type") in ("DUNGEON_ENTERED","DUNGEON_REJECTED")]
    assert dun_events, "expected dungeon accepted/rejected event"
    last = dun_events[-1]
    if last.get("type") == "DUNGEON_REJECTED":
        assert last.get("payload", {}).get("code") != "travel_required_not_at_location"
