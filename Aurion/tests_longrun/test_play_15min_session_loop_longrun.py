"""KROK 55: 15-minute session automatic test (longrun lane).

Moved out of the default discovery path to keep the fast lane stable.

Run via:
  pytest -q tests_longrun --run-longrun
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


@pytest.mark.longrun
def test_play_15min_session_loop(tmp_path: Path):
    """Simulate 15 minutes of gameplay with complete session loop."""

    wd = tmp_path / "workdir"

    init_workdir(str(wd), seed=1, season_length_ticks=2000)

    contract_path = wd / "contract.json"
    contract_path.write_text(json.dumps({}), encoding="utf-8")

    player_id = "p1"

    write_command(
        str(wd),
        player_id=player_id,
        command_type="REGISTER",
        payload={"nickname": "TestPlayer", "village_name": "TestVillage", "x": 5, "y": 5},
        client_request_id="test_15min_register",
    )
    run_tick(str(wd), contract_path=str(contract_path))

    status = read_status_summary(str(wd), player_id)
    village_id = status.get("village_id")
    assert village_id, "Village should be created"

    quest_def = None
    try:
        repo_root = Path(__file__).resolve().parents[1]
        qpath = repo_root / "game" / "content" / "quests" / "open_beta_quests_v1.json"
        if qpath.exists():
            qdoc = json.loads(qpath.read_text(encoding="utf-8"))
            qlines = qdoc.get("questlines", {})
            for qline in qlines.values():
                if isinstance(qline, dict):
                    quests = qline.get("quests", [])
                    for q in quests:
                        if isinstance(q, dict) and q.get("id") == "q1_found_village":
                            quest_def = q
                            break
                if quest_def:
                    break
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        quest_def = None

    if quest_def:
        result = claim_quest_reward(
            workdir=str(wd),
            player_id=player_id,
            quest_id="q1_found_village",
            client_request_id="test_15min_quest1",
            quest_def=quest_def,
        )
        assert result.get("ok"), f"Quest 1 claim should succeed: {result}"

    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    villages = villages_doc.get("villages", {})
    player_v = villages.get(village_id, {})
    if isinstance(player_v, dict):
        player_v["resources"] = {"wood": 500, "clay": 500, "iron": 500, "food": 500}
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(
        json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    for building in ["barracks", "warehouse", "wall"]:
        write_command(
            str(wd),
            player_id=player_id,
            command_type="BUILD",
            payload={"village_id": village_id, "building": building},
            client_request_id=f"test_15min_build_{building}",
        )
        for _ in range(20):
            run_tick(str(wd), contract_path=str(contract_path))

    for unit, cnt in [("militia", 10), ("archer", 5), ("scout", 3)]:
        write_command(
            str(wd),
            player_id=player_id,
            command_type="TRAIN",
            payload={"village_id": village_id, "unit": unit, "count": cnt},
            client_request_id=f"test_15min_train_{unit}",
        )
        for _ in range(12):
            run_tick(str(wd), contract_path=str(contract_path))

    offer = create_offer(
        workdir=str(wd),
        player_id=player_id,
        give={"wood": 50},
        take={"clay": 50},
        client_tx_id="test_15min_offer",
    )
    assert offer.get("ok"), f"create_offer failed: {offer}"

    accept = accept_offer(
        workdir=str(wd),
        player_id=player_id,
        offer_id=str(offer.get("offer_id") or ""),
        client_tx_id="test_15min_accept",
    )
    assert accept.get("ok"), f"accept_offer failed: {accept}"

    a = create_alliance(str(wd), leader_player_id=player_id, name="A", tag="A")
    assert isinstance(a, dict)
    alliance_id = str(a.get("alliance_id") or "")
    assert alliance_id
    j = join_alliance(str(wd), player_id=player_id, alliance_id=alliance_id)
    assert isinstance(j, dict)

    prog = get_alliance_objective_progress(str(wd), alliance_id=alliance_id)
    assert isinstance(prog, dict)
