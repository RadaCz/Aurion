from __future__ import annotations

from tests.test_pvp_attack_creates_report_and_replay_link_v1 import (
    _find_village_id_by_owner,
    _resolve_and_get_battle_report,
    _setup_two_players_for_battle,
    _start_battle_command,
)


def test_battle_report_contains_tactics_used_v1(tmp_path, monkeypatch) -> None:
    wd, contract = _setup_two_players_for_battle(tmp_path, monkeypatch)
    from_vid = _find_village_id_by_owner(workdir=wd, owner_id="atk")
    to_vid = _find_village_id_by_owner(workdir=wd, owner_id="def")

    payload = {
        "from_village_id": from_vid,
        "to_village_id": to_vid,
        "troops": {"militia": 2},
        "mode": "ATTACK",
        "intent": "battle",
        # Explicitly provide only attacker tactic; server must still resolve defender.
        "tactics_attacker": "AGGRESSIVE_PUSH",
    }
    _start_battle_command(workdir=wd, payload=payload)
    rep = _resolve_and_get_battle_report(workdir=wd, contract=contract)

    assert isinstance(rep.get("attacker_tactic_used"), str) and str(rep.get("attacker_tactic_used") or "")
    assert isinstance(rep.get("defender_tactic_used"), str) and str(rep.get("defender_tactic_used") or "")

    breakdown = rep.get("tactic_effect_breakdown")
    assert isinstance(breakdown, dict)
    for side in ("attacker", "defender"):
        phases = breakdown.get(side)
        assert isinstance(phases, list)
        # At least one phase item must exist for known tactics.
        assert len(phases) >= 1
        it0 = phases[0]
        assert isinstance(it0, dict)
        assert isinstance(it0.get("damage_mult"), float)
        assert isinstance(it0.get("defense_mult"), float)
        # morale fields are required for SSOT explainability.
        assert isinstance(it0.get("morale_mult"), float)
        assert isinstance(it0.get("morale_shift"), int)
