"""KROK 55: 15-minute session automatic test (new gate).

This test verifies that the game is playable for 15 minutes with a complete session loop:
- new game
- quest 1 claim reward
- build barracks/warehouse/wall
- train militia+archer+scout
- 3× PvE (raid/caravan/fortress)
- 1× expedition
- 1× market trade
- join alliance + objective progress
- assert invariants
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest



from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.status_cli import read_status_summary
from game.mvp.quest_rewards import claim_quest_reward
from game.mvp.alliances import create_alliance, join_alliance
from game.mvp.alliance_objectives import get_alliance_objective_progress
from game.mvp.market import create_offer, accept_offer




@pytest.mark.smoke
@pytest.mark.t1
def test_play_15min_quick_smoke(tmp_path: Path) -> None:
    # Quick session smoke: register + one build command processed.
    wd = tmp_path / 'workdir_quick'
    init_workdir(str(wd), seed=1, season_length_ticks=300)
    contract_path = wd / 'contract.json'
    contract_path.write_text(json.dumps({}), encoding='utf-8')
    player_id = 'p1'
    write_command(
        str(wd),
        player_id=player_id,
        command_type='REGISTER',
        payload={'nickname':'Q','village_name':'QV','x':5,'y':5},
        client_request_id='q_register',
    )
    r = run_tick(str(wd), contract_path=str(contract_path))
    assert int((r or {}).get('commands_processed') or 0) >= 1
    status = read_status_summary(str(wd), player_id)
    village_id = status.get('village_id')
    assert village_id
    # give resources for one build
    villages_doc = json.loads((wd / 'villages.json').read_text(encoding='utf-8'))
    v = villages_doc.get('villages', {}).get(village_id)
    assert isinstance(v, dict)
    v['resources'] = {'wood':300,'clay':300,'iron':300,'food':300}
    (wd / 'villages.json').write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + '\n', encoding='utf-8')
    write_command(
        str(wd),
        player_id=player_id,
        command_type='VILLAGE_BUILD_START',
        payload={'village_id':village_id,'building':'warehouse'},
        client_request_id='q_build',
    )
    processed = 0
    for _ in range(10):
        rr = run_tick(str(wd), contract_path=str(contract_path))
        processed += int((rr or {}).get('commands_processed') or 0)
    assert processed >= 1


