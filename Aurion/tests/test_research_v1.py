from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.demo_seed import seed_demo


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
        w = json.loads((Path(workdir) / "world.json").read_text(encoding="utf-8"))
        cur = int((w.get("tick") if isinstance(w, dict) else 0) or 0)
    except (json.JSONDecodeError, ValueError, TypeError, FileNotFoundError, OSError):
        cur = 0
    cmd["tick"] = cur
    _append_jsonl(Path(workdir) / "commands.jsonl", cmd)


def _run_ticks(workdir: str, n: int) -> None:
    for _ in range(n):
        run_tick(workdir, contract_path="game/CANON_GAME_CORE.md")


def test_research_prereq_enforced(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)

    _send_cmd(wd, {"id": "r0", "type": "RESEARCH_START", "player_id": "tg_1", "payload": {"tech_id": "logistics_1"}})
    _run_ticks(wd, 1)
    evs = _read_jsonl(Path(wd) / "events.jsonl")
    rej = [e for e in evs if e.get("type") == "COMMAND_REJECTED" and (e.get("payload") or {}).get("tech_id") == "logistics_1"]
    assert rej
    assert rej[-1]["payload"]["reason"] == "missing_prereq"

    _send_cmd(wd, {"id": "r1", "type": "RESEARCH_START", "player_id": "tg_1", "payload": {"tech_id": "industry_1"}})
    _run_ticks(wd, 1)
    evs = _read_jsonl(Path(wd) / "events.jsonl")
    started = [e for e in evs if e.get("type") == "RESEARCH_STARTED" and (e.get("payload") or {}).get("tech_id") == "industry_1"]
    assert started
    end_tick = int(started[-1]["payload"]["end_tick"])
    world = json.loads((Path(wd) / "world.json").read_text(encoding="utf-8"))
    cur = int(world.get("tick") or 0)
    if end_tick >= cur:
        _run_ticks(wd, (end_tick - cur) + 1)

    _send_cmd(wd, {"id": "r2", "type": "RESEARCH_START", "player_id": "tg_1", "payload": {"tech_id": "logistics_1"}})
    _run_ticks(wd, 1)
    evs = _read_jsonl(Path(wd) / "events.jsonl")
    started2 = [e for e in evs if e.get("type") == "RESEARCH_STARTED" and (e.get("payload") or {}).get("tech_id") == "logistics_1"]
    assert started2


def test_research_ticks_complete_deterministic(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)

    _send_cmd(wd, {"id": "r1", "type": "RESEARCH_START", "player_id": "tg_1", "payload": {"tech_id": "industry_1"}})
    _run_ticks(wd, 1)
    evs = _read_jsonl(Path(wd) / "events.jsonl")
    started = [e for e in evs if e.get("type") == "RESEARCH_STARTED" and (e.get("payload") or {}).get("tech_id") == "industry_1"]
    assert started
    end_tick = int(started[-1]["payload"]["end_tick"])
    world = json.loads((Path(wd) / "world.json").read_text(encoding="utf-8"))
    cur = int(world.get("tick") or 0)
    if end_tick >= cur:
        _run_ticks(wd, (end_tick - cur) + 1)

    evs = _read_jsonl(Path(wd) / "events.jsonl")
    done = [e for e in evs if e.get("type") == "RESEARCH_COMPLETED" and (e.get("payload") or {}).get("tech_id") == "industry_1"]
    assert done


def test_research_effect_applied_via_ruleset(tmp_path: Path) -> None:
    wd1 = str(tmp_path / "w1")
    wd2 = str(tmp_path / "w2")
    Path(wd1).mkdir(parents=True, exist_ok=True)
    Path(wd2).mkdir(parents=True, exist_ok=True)
    init_workdir(wd1)
    init_workdir(wd2)
    seed_demo(wd1)
    seed_demo(wd2)

    # complete industry_1 in wd1
    _send_cmd(wd1, {"id": "r1", "type": "RESEARCH_START", "player_id": "tg_1", "payload": {"tech_id": "industry_1"}})
    _run_ticks(wd1, 1)
    evs = _read_jsonl(Path(wd1) / "events.jsonl")
    started = [e for e in evs if e.get("type") == "RESEARCH_STARTED" and (e.get("payload") or {}).get("tech_id") == "industry_1"]
    assert started
    end_tick = int(started[-1]["payload"]["end_tick"])
    world = json.loads((Path(wd1) / "world.json").read_text(encoding="utf-8"))
    cur = int(world.get("tick") or 0)
    ticks_to_complete = 0
    if end_tick >= cur:
        ticks_to_complete = (end_tick - cur) + 1
        _run_ticks(wd1, ticks_to_complete)

    # keep world tick in sync so resources match
    if ticks_to_complete:
        _run_ticks(wd2, ticks_to_complete)

    # align ticks before issuing VILLAGE_BUILD_START
    world1 = json.loads((Path(wd1) / "world.json").read_text(encoding="utf-8"))
    world2 = json.loads((Path(wd2) / "world.json").read_text(encoding="utf-8"))
    t1 = int(world1.get("tick") or 0)
    t2 = int(world2.get("tick") or 0)
    if t1 > t2:
        _run_ticks(wd2, t1 - t2)

    # enqueue the same VILLAGE_BUILD_START in both workdirs
    _send_cmd(wd1, {"id": "b1", "type": "VILLAGE_BUILD_START", "player_id": "tg_1", "payload": {"village_id": "v_001", "building": "farm"}})
    _send_cmd(wd2, {"id": "b2", "type": "VILLAGE_BUILD_START", "player_id": "tg_1", "payload": {"village_id": "v_001", "building": "farm"}})
    _run_ticks(wd1, 1)
    _run_ticks(wd2, 1)

    v1 = json.loads((Path(wd1) / "villages.json").read_text(encoding="utf-8"))
    v2 = json.loads((Path(wd2) / "villages.json").read_text(encoding="utf-8"))
    q1 = v1.get("villages", {}).get("v_001", {}).get("build_queue") or []
    q2 = v2.get("villages", {}).get("v_001", {}).get("build_queue") or []
    assert (v1.get("villages", {}).get("v_001", {}).get("build_active") or {}).get("active") is True
    assert (v2.get("villages", {}).get("v_001", {}).get("build_active") or {}).get("active") is True
    t1 = int((v1.get("villages", {}).get("v_001", {}).get("build_active") or {}).get("finish_tick") or 0)
    t2 = int((v2.get("villages", {}).get("v_001", {}).get("build_active") or {}).get("finish_tick") or 0)
    assert t1 <= t2 - 1
