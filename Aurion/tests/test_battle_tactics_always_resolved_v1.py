from __future__ import annotations

from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick

from tests.test_pvp_attack_creates_report_and_replay_link_v1 import (
    _find_village_id_by_owner,
    _resolve_and_get_battle_report,
    _set_troops,
    _setup_two_players_for_battle,
    _start_battle_command,
)


def test_battle_tactics_always_resolved_v1(tmp_path, monkeypatch) -> None:
    wd, contract = _setup_two_players_for_battle(tmp_path, monkeypatch)
    from_vid = _find_village_id_by_owner(workdir=wd, owner_id="atk")
    to_vid = _find_village_id_by_owner(workdir=wd, owner_id="def")

    # Start without tactics fields.
    payload = {
        "from_village_id": from_vid,
        "to_village_id": to_vid,
        "troops": {"militia": 2},
        "mode": "ATTACK",
        "intent": "battle",
    }
    _start_battle_command(workdir=wd, payload=payload)
    rep = _resolve_and_get_battle_report(workdir=wd, contract=contract)

    assert isinstance(rep.get("attacker_tactic_used"), str) and str(rep.get("attacker_tactic_used") or "")
    assert isinstance(rep.get("defender_tactic_used"), str) and str(rep.get("defender_tactic_used") or "")

    tes = rep.get("tactic_effect_summary")
    assert isinstance(tes, dict)
    assert isinstance(tes.get("attacker"), str)
    assert isinstance(tes.get("defender"), str)
