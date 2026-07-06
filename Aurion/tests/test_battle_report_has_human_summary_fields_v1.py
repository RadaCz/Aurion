from __future__ import annotations

from pathlib import Path

from tests.test_pvp_attack_creates_report_and_replay_link_v1 import (
    _find_village_id_by_owner,
    _resolve_and_get_battle_report,
    _setup_two_players_for_battle,
    _start_battle_command,
)


def test_battle_report_has_human_summary_fields_v1(tmp_path, monkeypatch) -> None:
    wd, contract = _setup_two_players_for_battle(tmp_path, monkeypatch)
    from_vid = _find_village_id_by_owner(workdir=wd, owner_id='atk')
    to_vid = _find_village_id_by_owner(workdir=wd, owner_id='def')

    payload = {
        'from_village_id': from_vid,
        'to_village_id': to_vid,
        'troops': {'militia': 2},
        'mode': 'ATTACK',
        'intent': 'battle',
    }
    _start_battle_command(workdir=wd, payload=payload)
    rep = _resolve_and_get_battle_report(workdir=wd, contract=contract)

    assert isinstance(rep.get('summary_sentence'), str) and rep.get('summary_sentence')
    assert isinstance(rep.get('rounds_count'), int)
    assert isinstance(rep.get('damage_total_attacker'), int)
    assert isinstance(rep.get('damage_total_defender'), int)
    assert isinstance(rep.get('units_before'), dict)
    assert isinstance(rep.get('units_after'), dict)
    assert isinstance(rep.get('loot_summary'), dict)
