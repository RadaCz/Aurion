from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def _append_jsonl(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + '\n')


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding='utf-8'))


def _read_events(workdir: Path) -> list[dict]:
    p = workdir / 'events.jsonl'
    if not p.exists():
        return []
    out: list[dict] = []
    for line in p.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        out.append(json.loads(line))
    return out


@pytest.mark.smoke
@pytest.mark.t0
def test_expedition_choose_dispatch_legacy_vs_session_does_not_conflict(tmp_path: Path) -> None:
    # --- legacy choose ---
    wd = tmp_path / 'legacy'
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd))
    seed_demo(str(wd))

    # Minimal legacy expedition state with a ready choice.
    eid = "exp_legacy_1"
    choice_id = "choice_1"
    exp_state = {
        "schema": "alpha_expeditions_v1",
        "players": {"tg_1": {"active_expedition_id": eid, "choices": [{"choice_id": choice_id, "kind": "test"}]}},
        "expeditions": {
            eid: {
                "schema": "alpha_expedition_v1",
                "id": eid,
                "player_id": "tg_1",
                "expedition_id": "tutorial_keyrun",
                "status": "IN_PROGRESS",
                "arrive_tick": 0,
                "seed": 1,
            }
        },
    }
    (wd / 'expeditions.json').write_text(json.dumps(exp_state, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')

    cmds = wd / 'commands.jsonl'

    _append_jsonl(cmds, {"id": "e_choose", "type": "EXPEDITION_CHOOSE", "player_id": "tg_1", "tick": 2, "payload": {"expedition_id": eid, "choice_id": choice_id}})
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    # Must not be mis-routed into session schema.
    ev = _read_events(wd)
    assert not any(e.get('type') == 'COMMAND_REJECTED' and e.get('payload', {}).get('code') == 'expedition_bad_payload' for e in ev)

    # --- session choose ---
    wd2 = tmp_path / 'session'
    wd2.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd2))
    seed_demo(str(wd2))

    players_p = wd2 / 'players.json'
    pdoc = _read_json(players_p)
    pdoc.setdefault('players', {}).setdefault('tg_1', {})
    pdoc['players']['tg_1']['x'] = 0
    pdoc['players']['tg_1']['y'] = 0
    players_p.write_text(json.dumps(pdoc, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')

    write_command(str(wd2), player_id='tg_1', command_type='EXPEDITION_START', payload={"x": 0, "y": 0}, client_request_id='exp_start:0:0:1')
    run_tick(str(wd2), contract_path="game/CANON_GAME_CORE.md")

    started = sorted((wd2 / 'reports').glob('expedition_started_*.json'))
    assert started
    started_doc = json.loads(started[0].read_text(encoding='utf-8'))
    session_id = started_doc.get('session_id') or started_doc.get('payload', {}).get('session_id')
    assert isinstance(session_id, str) and session_id

    # Choose A
    write_command(str(wd2), player_id='tg_1', command_type='EXPEDITION_CHOOSE', payload={"session_id": session_id, "choice": "A"}, client_request_id=f'exp_choose:{session_id}:A:1')
    run_tick(str(wd2), contract_path="game/CANON_GAME_CORE.md")

    chosen = list((wd2 / 'reports').glob(f'expedition_choice_{session_id}_A.json'))
    assert chosen, 'expected expedition_choice_<session>_A.json report'
