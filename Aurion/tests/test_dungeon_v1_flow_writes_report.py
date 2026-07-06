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


def _send_cmd(workdir: str, cmd: dict) -> None:
    try:
        w = json.loads((Path(workdir) / 'world.json').read_text(encoding='utf-8'))
        cur = int((w.get('tick') if isinstance(w, dict) else 0) or 0)
    except (json.JSONDecodeError, ValueError, TypeError, FileNotFoundError, OSError):
        cur = 0
    cmd['tick'] = cur
    _append_jsonl(Path(workdir) / 'commands.jsonl', cmd)


def _run_ticks(workdir: str, n: int) -> None:
    for _ in range(n):
        run_tick(workdir, contract_path="game/CANON_GAME_CORE.md")


def _set_player_xy(workdir: str, player_id: str, x: int, y: int) -> None:
    players_p = Path(workdir) / "players.json"
    doc = json.loads(players_p.read_text(encoding="utf-8"))
    doc.setdefault("players", {})
    ps = doc["players"]
    if not isinstance(ps, dict):
        ps = {}
        doc["players"] = ps
    pstate = ps.get(player_id)
    if not isinstance(pstate, dict):
        pstate = {"name": player_id}
        ps[player_id] = pstate
    pstate["x"] = int(x)
    pstate["y"] = int(y)
    players_p.write_text(json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def test_dungeon_v1_flow_writes_report_and_replay(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)

    # Ensure we have troops to send (P34 squad binding)
    villages_p = Path(wd) / "villages.json"
    vdoc = json.loads(villages_p.read_text(encoding="utf-8"))
    vdoc.setdefault("villages", {})
    v = vdoc["villages"].get("v_001")
    assert isinstance(v, dict)
    v.setdefault("troops", {})
    v["troops"]["militia"] = 10
    v["troops"]["archer"] = int(v["troops"].get("archer", 0) or 0)
    villages_p.write_text(json.dumps(vdoc, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")

    _send_cmd(wd, {"id":"h1","type":"HERO_CREATE","player_id":"tg_1","payload":{"class":"warrior"}})
    _run_ticks(wd, 1)

    # Find a dungeon POI deterministically near origin (seed=1 in demo).
    found = None
    for dx in range(-50, 51):
        for dy in range(-50, 51):
            poi = _poi_at(1, dx, dy)
            if poi and poi.get("type") == "dungeon":
                found = (dx, dy)
                break
        if found:
            break
    assert found is not None
    x, y = found

    _set_player_xy(wd, "tg_1", x, y)

    _send_cmd(wd, {"id":"d1","type":"DUNGEON_ENTER","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","x":x,"y":y,"village_id":"v_001","squad":{"militia":1,"archer":0},"tactic":"raid"}})
    _run_ticks(wd, 1)

    evs = _read_jsonl(Path(wd)/"events.jsonl")
    entered = [e for e in evs if e.get("type") == "DUNGEON_ENTERED"]
    assert entered, "expected DUNGEON_ENTERED event"
    dungeon_id = entered[-1]["payload"]["dungeon_id"]

    # Wait until eta_tick
    doc = json.loads((Path(wd)/"dungeons.json").read_text(encoding="utf-8"))
    run = [it for it in doc.get("items") if it.get("dungeon_id")==dungeon_id][0]
    eta = int(run.get("eta_tick") or 0)
    world = json.loads((Path(wd)/"world.json").read_text(encoding="utf-8"))
    cur = int(world.get("tick") or 0)
    if eta > cur:
        _run_ticks(wd, eta-cur)

    # Choose A on each step to resolve
    for i in range(3):
        _send_cmd(wd, {"id":f"c{i}","type":"DUNGEON_CHOOSE","player_id":"tg_1","payload":{"dungeon_id":dungeon_id,"choice":"A"}})
        _run_ticks(wd, 1)

    report_p = Path(wd)/"reports"/f"dungeon_{dungeon_id}.json"
    replay_p = Path(wd)/"replays"/f"dungeon_{dungeon_id}.json"
    assert report_p.exists()
    assert replay_p.exists()
