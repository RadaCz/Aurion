from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.dao_schema import validate_proposal
from game.mvp.governance import apply_governance, snapshot_voting_power
from game.mvp.tick_runner import apply_event
from game.mvp.economy_governor import govern
from game.mvp.rulesets import get_ruleset


def test_dao_proposal_schema_valid() -> None:
    p = {"type": "PATCH_RULESET", "proposal_id": "p1", "created_by": "u1", "payload": {"diff": {"taxes": {"upkeep_rate_bonus": 1}}}, "votes": {"yes": [], "no": []}}
    validate_proposal(p)
    p2 = {"type": "END_SEASON", "proposal_id": "p2", "created_by": "u1", "votes": {"yes": [], "no": []}}
    validate_proposal(p2)


def test_vote_snapshot_deterministic() -> None:
    players = {"players": {"a": {}, "b": {}}}
    s1 = snapshot_voting_power(players)
    s2 = snapshot_voting_power(players)
    assert s1 == s2


def test_apply_only_on_tick_boundary() -> None:
    world = {"seed": 1, "tick": 5, "governance": {"active_proposals": [], "accepted_proposals": []}}
    players = {"players": {"u1": {}}}
    villages = {"villages": {}}
    p = {"type": "END_SEASON", "proposal_id": "p1", "created_by": "u1", "votes": {"yes": ["u1", "u2"], "no": []}, "apply_tick": 6}
    world["governance"]["active_proposals"] = [p]
    evs = []
    apply_governance(world, players, villages, emit_event=evs.append)
    assert not world.get("season_end_requested")


def test_ruleset_patch_artifact_written(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    ev = {
        "schema": "event_v0",
        "id": "e1",
        "execute_tick": 1,
        "type": "DAO_APPLIED",
        "payload": {"proposal_id": "p1", "effect": {"ruleset_patch": {"taxes": {"upkeep_rate_bonus": 1}}}},
    }
    res = apply_event({"tick": 1}, {"players": {}}, {"villages": {}}, ev, wd / "reports")
    assert res["applied"] is True
    assert (wd / "reports" / "ruleset_patch_p1.json").exists()
    assert (wd / "reports" / "dao_apply_p1.json").exists()


def test_ruleset_change_affects_governor_next_tick() -> None:
    world = {"params": {"resource_cap": 100}, "ruleset_patch": {"taxes": {"upkeep_rate_bonus": 2}}}
    villages = {"villages": {"v1": {"owner_id": "p1", "resources": {"food": 10}, "troops": {"militia": 10}, "buildings": {}}}}
    market = {"offers": {}}
    ledger = {"heroes": []}
    ruleset = get_ruleset(world)
    ruleset["economy_state"] = {"upkeep_rates": {"food_per_10_troops": 1}}
    mutations, _ = govern(world, villages, market, ledger, tick=1, ruleset=ruleset)
    deltas = [m for m in mutations.get("village_resource_set") if m.get("resource") == "food" and "delta" in m]
    assert deltas
    assert int(deltas[-1]["delta"]) == -3


def test_dao_guardrails_enforced() -> None:
    world = {"seed": 1, "tick": 1, "governance": {"active_proposals": [], "accepted_proposals": []}}
    players = {"players": {"u1": {}}}
    villages = {"villages": {}}
    p = {"type": "PATCH_RULESET", "proposal_id": "p1", "created_by": "u1", "payload": {"diff": {"taxes": {"storage_tax_milli": 999}}}, "votes": {"yes": ["u1", "u2"], "no": []}}
    world["governance"]["active_proposals"] = [p]
    with pytest.raises(ValueError):
        apply_governance(world, players, villages, emit_event=lambda _ev: None)
