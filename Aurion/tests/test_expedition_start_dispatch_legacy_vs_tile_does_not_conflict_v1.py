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
def test_expedition_start_dispatch_legacy_vs_tile_does_not_conflict(tmp_path: Path) -> None:
    # --- legacy flow ---
    wd = tmp_path / 'legacy'
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd))
    seed_demo(str(wd))

    # Minimal legacy expedition state (avoid coupling to EXPEDITION_SEND wiring).
    eid = "exp_legacy_1"
    exp_state = {
        "schema": "alpha_expeditions_v1",
        "players": {"tg_1": {"active_expedition_id": eid}},
        "expeditions": {
            eid: {
                "schema": "alpha_expedition_v1",
                "id": eid,
                "player_id": "tg_1",
                "expedition_id": "tutorial_keyrun",
                "status": "ARRIVED",
                "arrive_tick": 0,
                "seed": 1,
            }
        },
    }
    (wd / 'expeditions.json').write_text(json.dumps(exp_state, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')

    cmds = wd / 'commands.jsonl'

    _append_jsonl(cmds, {"id": "e_start", "type": "EXPEDITION_START", "player_id": "tg_1", "tick": 1, "payload": {"expedition_id": eid}})
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    # Must not be mis-routed into session schema.
    ev = _read_events(wd)
    assert not any(e.get('type') == 'COMMAND_REJECTED' and e.get('payload', {}).get('code') == 'expedition_bad_payload' for e in ev)

    # --- tile/session flow ---
    wd2 = tmp_path / 'tile'
    wd2.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd2))
    seed_demo(str(wd2))

    # Ensure player is at (0,0) for start.
    players_p = wd2 / 'players.json'
    pdoc = _read_json(players_p)
    assert isinstance(pdoc, dict)
    pdoc.setdefault('players', {}).setdefault('tg_1', {})
    pdoc['players']['tg_1']['x'] = 0
    pdoc['players']['tg_1']['y'] = 0
    players_p.write_text(json.dumps(pdoc, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')

    write_command(str(wd2), player_id='tg_1', command_type='EXPEDITION_START', payload={"x": 0, "y": 0}, client_request_id='exp_start:0:0:1')
    run_tick(str(wd2), contract_path="game/CANON_GAME_CORE.md")

    reports_dir = wd2 / 'reports'
    started = list(reports_dir.glob('expedition_started_*.json'))
    assert started, 'expected expedition_started_<session>.json report'
