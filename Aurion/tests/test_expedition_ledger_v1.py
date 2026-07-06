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
    w = json.loads((Path(workdir) / "world.json").read_text(encoding="utf-8"))
    cmd["tick"] = int(w.get("tick") or 0)
    _append_jsonl(Path(workdir) / "commands.jsonl", cmd)


def _run_ticks(workdir: str, n: int) -> None:
    for _ in range(n):
        run_tick(workdir, contract_path="game/CANON_GAME_CORE.md")


def test_expedition_scene_chain_deterministic(tmp_path: Path) -> None:
    wd1 = str(tmp_path / "w1")
    wd2 = str(tmp_path / "w2")
    init_workdir(wd1)
    init_workdir(wd2)
    seed_demo(wd1)
    seed_demo(wd2)

    _send_cmd(wd1, {"id":"h1","type":"HERO_CREATE","player_id":"tg_1","payload":{"class":"warrior"}})
    _send_cmd(wd2, {"id":"h1","type":"HERO_CREATE","player_id":"tg_1","payload":{"class":"warrior"}})
    _run_ticks(wd1, 1)
    _run_ticks(wd2, 1)

    _send_cmd(wd1, {"id":"c1","type":"EXPEDITION_SEND","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","from_village_id":"v_001","expedition_key":"ruins_01"}})
    _send_cmd(wd2, {"id":"c1","type":"EXPEDITION_SEND","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","from_village_id":"v_001","expedition_key":"ruins_01"}})
    _run_ticks(wd1, 1)
    _run_ticks(wd2, 1)

    ev1 = [e for e in _read_jsonl(Path(wd1)/"events.jsonl") if e.get("type")=="EXPEDITION_SENT"][-1]
    ev2 = [e for e in _read_jsonl(Path(wd2)/"events.jsonl") if e.get("type")=="EXPEDITION_SENT"][-1]
    exp1 = ev1["payload"]["expedition_id"]
    exp2 = ev2["payload"]["expedition_id"]

    _run_ticks(wd1, 3)
    _run_ticks(wd2, 3)
    _send_cmd(wd1, {"id":"s1","type":"EXPEDITION_START","player_id":"tg_1","payload":{"expedition_id":exp1}})
    _send_cmd(wd2, {"id":"s1","type":"EXPEDITION_START","player_id":"tg_1","payload":{"expedition_id":exp2}})
    _run_ticks(wd1, 1)
    _run_ticks(wd2, 1)

    # choose deterministic path
    for i, choice in enumerate(["force", "push", "open"]):
        _send_cmd(wd1, {"id":f"c{i}","type":"EXPEDITION_CHOOSE","player_id":"tg_1","payload":{"expedition_id":exp1,"choice_id":choice}})
        _send_cmd(wd2, {"id":f"c{i}","type":"EXPEDITION_CHOOSE","player_id":"tg_1","payload":{"expedition_id":exp2,"choice_id":choice}})
        _run_ticks(wd1, 1)
        _run_ticks(wd2, 1)

    rep1 = json.loads((Path(wd1) / "replays" / f"expedition_{exp1}.json").read_text(encoding="utf-8"))
    rep2 = json.loads((Path(wd2) / "replays" / f"expedition_{exp2}.json").read_text(encoding="utf-8"))
    assert rep1.get("steps") == rep2.get("steps")


def test_expedition_rewards_through_ledger(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)
    _send_cmd(wd, {"id":"h1","type":"HERO_CREATE","player_id":"tg_1","payload":{"class":"warrior"}})
    _run_ticks(wd, 1)
    _send_cmd(wd, {"id":"c1","type":"EXPEDITION_SEND","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","from_village_id":"v_001","expedition_key":"ruins_01"}})
    _run_ticks(wd, 1)
    exp_id = [e for e in _read_jsonl(Path(wd)/"events.jsonl") if e.get("type")=="EXPEDITION_SENT"][-1]["payload"]["expedition_id"]
    _run_ticks(wd, 3)
    _send_cmd(wd, {"id":"s1","type":"EXPEDITION_START","player_id":"tg_1","payload":{"expedition_id":exp_id}})
    _run_ticks(wd, 1)
    _send_cmd(wd, {"id":"c2","type":"EXPEDITION_CHOOSE","player_id":"tg_1","payload":{"expedition_id":exp_id,"choice_id":"open"}})
    _run_ticks(wd, 1)
    led = Path(wd) / "ledger.jsonl"
    assert led.exists()
    assert "expedition_reward" in led.read_text(encoding="utf-8")
