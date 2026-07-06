"""Season buff DAO vote loop tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from game.mvp.season_buff_vote_v1 import (
    build_initial_season_buff_proposal,
    build_season_buff_vote_surface,
    is_season_buff_proposal,
)
from game.mvp.tick_runner import init_workdir, run_tick, load_state

CONTRACT = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"


def test_initial_world_seeds_season_buff_proposal(tmp_path: Path) -> None:
    gwd = tmp_path / "w"
    init_workdir(str(gwd), seed=2, season_length_ticks=200)
    world, _, _ = load_state(str(gwd))
    gov = world.get("governance") if isinstance(world.get("governance"), dict) else {}
    active = gov.get("active_proposals") if isinstance(gov.get("active_proposals"), list) else []
    assert any(is_season_buff_proposal(p) for p in active if isinstance(p, dict))


def test_season_buff_surface_visible_act2(tmp_path: Path) -> None:
    p = build_initial_season_buff_proposal(seed=1)
    world = {
        "governance": {"active_proposals": [p], "accepted_proposals": [], "proposal_seq": 1},
    }
    s = build_season_buff_vote_surface(world, player_id="p1", act=2)
    assert s["visible"] is True
    assert s["featured"]["can_vote"] is True


def test_dao_season_buff_loop_gate(tmp_path: Path) -> None:
    from tools.dao_season_buff_loop_gate_v1 import run_gate

    doc = run_gate(workdir=tmp_path / "gate")
    assert doc["verdict"] == "DAO_SEASON_BUFF_LOOP_PASS"
    assert doc["ok"] is True
