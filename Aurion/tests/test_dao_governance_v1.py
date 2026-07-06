from __future__ import annotations

import json
from pathlib import Path
import pytest

from game.mvp.dao_schema import validate_proposal
from game.mvp.governance import apply_governance, snapshot_voting_power, apply_proposal
from game.mvp.tick_runner import init_workdir, run_tick


def test_dao_proposal_schema_valid() -> None:
    p = {"proposal_id": "p1", "created_by": "alice", "type": "PATCH_RULESET", "payload": {"diff": {"taxes": {"storage_tax_milli": 10}}}, "votes": {"yes": ["a","b"], "no": []}}
    validate_proposal(p)


def test_vote_snapshot_deterministic() -> None:
    players = {"players": {"b": {}, "a": {}, "c": {}}}
    snap = snapshot_voting_power(players)
    assert list(snap.keys()) == ["a", "b", "c"]


def test_apply_only_on_tick_boundary(tmp_path: Path) -> None:
    world = {"seed": 1, "tick": 5, "governance": {"active_proposals": [{"proposal_id": "p1", "created_by": "alice", "type": "CHANGE_RULESET", "payload": {"ruleset_id": "base_v1"}, "apply_tick": 6, "votes": {"yes": ["a","b"], "no": []}}], "accepted_proposals": []}}
    players = {"players": {"a": {}, "b": {}}}
    villages = {"villages": {}}
    evs = []
    apply_governance(world, players, villages, emit_event=evs.append)
    assert not world["governance"]["accepted_proposals"]


def test_ruleset_patch_artifact_written(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=10)
    # Add players for voting power snapshot
    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    players["players"]["a"] = {}
    players["players"]["b"] = {}
    (wd / "players.json").write_text(json.dumps(players, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    world["governance"]["active_proposals"] = [{
        "proposal_id": "p1",
        "created_by": "alice",
        "type": "PATCH_RULESET",
        "payload": {"diff": {"taxes": {"storage_tax_milli": 10}}},
        "votes": {"yes": ["a","b"], "no": []},
        "apply_tick": int(world.get("tick") or 0),
    }]
    (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    assert (wd / "reports" / "ruleset_patch_p1.json").exists()
    assert (wd / "reports" / "dao_apply_p1.json").exists()


def test_ruleset_change_affects_governor_next_tick(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=10)
    # Add players for voting power snapshot
    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    players["players"]["a"] = {}
    players["players"]["b"] = {}
    (wd / "players.json").write_text(json.dumps(players, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    world["governance"]["active_proposals"] = [{
        "proposal_id": "p1",
        "created_by": "alice",
        "type": "PATCH_RULESET",
        "payload": {"diff": {"taxes": {"storage_tax_milli": 25}}},
        "votes": {"yes": ["a","b"], "no": []},
        "apply_tick": int(world.get("tick") or 0),
    }]
    (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    econ = json.loads((wd / "economy_state.json").read_text(encoding="utf-8"))
    assert int((econ.get("tax_rates") or {}).get("storage_tax_milli") or 0) == 25


def test_dao_guardrails_enforced() -> None:
    with pytest.raises(ValueError):
        apply_proposal(
            world={"epoch_ruleset_id": "base_v1"},
            p={"proposal_id": "p1", "created_by": "alice", "type": "PATCH_RULESET", "payload": {"diff": {"taxes": {"storage_tax_milli": 999}}}, "votes": {"yes": ["a","b"], "no": []}},
            emit_event=lambda x: None,
            seed=1,
            tick=1,
        )
