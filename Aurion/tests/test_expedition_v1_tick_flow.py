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
    # Commands must not be in the past; stamp with current world tick.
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


def test_expedition_v1_writes_report_and_replay(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)

    _send_cmd(wd, {"id":"h1","type":"HERO_CREATE","player_id":"tg_1","payload":{"class":"warrior"}})
    _run_ticks(wd, 1)

    _send_cmd(wd, {"id":"c1","type":"EXPEDITION_SEND","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","from_village_id":"v_001","expedition_key":"ruins_01"}})
    _run_ticks(wd, 1)

    exp_id = [e for e in _read_jsonl(Path(wd)/"events.jsonl") if isinstance(e, dict) and e.get("type")=="EXPEDITION_SENT"][-1]["payload"]["expedition_id"]

    # travel/arrive
    _run_ticks(wd, 5)

    _send_cmd(wd, {"id":"c2","type":"EXPEDITION_START","player_id":"tg_1","payload":{"expedition_id":exp_id}})
    _run_ticks(wd, 1)

    # multi-step: s0 -> s1 -> s3_end(resolve)
    _send_cmd(wd, {"id":"c3","type":"EXPEDITION_CHOOSE","player_id":"tg_1","payload":{"expedition_id":exp_id,"choice_id":"force"}})
    _run_ticks(wd, 1)
    _send_cmd(wd, {"id":"c4","type":"EXPEDITION_CHOOSE","player_id":"tg_1","payload":{"expedition_id":exp_id,"choice_id":"push"}})
    _run_ticks(wd, 1)
    _send_cmd(wd, {"id":"c5","type":"EXPEDITION_CHOOSE","player_id":"tg_1","payload":{"expedition_id":exp_id,"choice_id":"open"}})
    _run_ticks(wd, 1)

    report_p = Path(wd)/"reports"/f"expedition_{exp_id}.json"
    replay_p = Path(wd)/"replays"/f"expedition_{exp_id}.json"
    assert report_p.exists()
    assert replay_p.exists()


def test_expedition_v1_feed_events_order(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)

    _send_cmd(wd, {"id":"h1","type":"HERO_CREATE","player_id":"tg_1","payload":{"class":"warrior"}})
    _run_ticks(wd, 1)

    _send_cmd(wd, {"id":"c1","type":"EXPEDITION_SEND","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","from_village_id":"v_001","expedition_key":"ruins_01"}})
    _run_ticks(wd, 1)

    exp_id = [e for e in _read_jsonl(Path(wd)/"events.jsonl") if isinstance(e, dict) and e.get("type")=="EXPEDITION_SENT"][-1]["payload"]["expedition_id"]

    _run_ticks(wd, 5)

    _send_cmd(wd, {"id":"c2","type":"EXPEDITION_START","player_id":"tg_1","payload":{"expedition_id":exp_id}})
    _run_ticks(wd, 1)
    _send_cmd(wd, {"id":"c3","type":"EXPEDITION_CHOOSE","player_id":"tg_1","payload":{"expedition_id":exp_id,"choice_id":"force"}})
    _run_ticks(wd, 1)
    _send_cmd(wd, {"id":"c4","type":"EXPEDITION_CHOOSE","player_id":"tg_1","payload":{"expedition_id":exp_id,"choice_id":"push"}})
    _run_ticks(wd, 1)
    _send_cmd(wd, {"id":"c5","type":"EXPEDITION_CHOOSE","player_id":"tg_1","payload":{"expedition_id":exp_id,"choice_id":"open"}})
    _run_ticks(wd, 1)

    evs = [e for e in _read_jsonl(Path(wd)/"events.jsonl") if (e.get("payload") or {}).get("expedition_id")==exp_id]
    types = [e.get("type") for e in evs]
    assert "EXPEDITION_SENT" in types
    assert "EXPEDITION_ARRIVED" in types
    assert "EXPEDITION_RESOLVED" in types

    def _idx(t: str) -> int:
        return types.index(t)

    assert _idx("EXPEDITION_SENT") <= _idx("EXPEDITION_ARRIVED") <= _idx("EXPEDITION_RESOLVED")


def test_expedition_choose_invalid_choice_rejected_no_state_change(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)

    _send_cmd(wd, {"id":"h1","type":"HERO_CREATE","player_id":"tg_1","payload":{"class":"warrior"}})
    _run_ticks(wd, 1)

    _send_cmd(wd, {"id":"c1","type":"EXPEDITION_SEND","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","from_village_id":"v_001","expedition_key":"ruins_01"}})
    _run_ticks(wd, 1)
    exp_id = [e for e in _read_jsonl(Path(wd)/"events.jsonl") if isinstance(e, dict) and e.get("type")=="EXPEDITION_SENT"][-1]["payload"]["expedition_id"]
    _run_ticks(wd, 5)

    _send_cmd(wd, {"id":"c2","type":"EXPEDITION_START","player_id":"tg_1","payload":{"expedition_id":exp_id}})
    _run_ticks(wd, 1)

    before = json.loads((Path(wd)/"expeditions.json").read_text(encoding="utf-8"))
    _send_cmd(wd, {"id":"c3","type":"EXPEDITION_CHOOSE","player_id":"tg_1","payload":{"expedition_id":exp_id,"choice_id":"INVALID"}})
    _run_ticks(wd, 1)
    after = json.loads((Path(wd)/"expeditions.json").read_text(encoding="utf-8"))

    assert before == after, "state should not change on invalid choice"
    report_p = Path(wd)/"reports"/f"expedition_{exp_id}.json"
    assert not report_p.exists(), "no report should be created on invalid choice"
