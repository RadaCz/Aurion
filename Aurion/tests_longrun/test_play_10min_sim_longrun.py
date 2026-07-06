"""KROK 52: 10-minute play simulation test (longrun lane).

This test is intentionally placed outside the default discovery path to keep the
fast test lane stable. Run via:

  pytest -q tests_longrun --run-longrun
"""

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.status_cli import read_status_summary


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    wd = tmp_path / "play_10min"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    return wd


@pytest.mark.longrun
def test_play_10min_sim(workdir: Path) -> None:
    """Simulate 10 minutes of gameplay (60 ticks at 10s/tick = 600s)."""

    player_id = "test_player_10min"

    write_command(
        str(workdir),
        player_id=player_id,
        command_type="REGISTER",
        payload={"nickname": "TestPlayer", "village_name": "TestVillage", "x": 0, "y": 0},
        client_request_id="test_10min_register",
    )

    contract_path = str(workdir / "contract.json")
    Path(contract_path).write_text(json.dumps({}), encoding="utf-8")
    run_tick(str(workdir), contract_path)

    status = read_status_summary(str(workdir), player_id)
    village_id = status.get("village_id")
    assert village_id, "Village should be created"

    write_command(
        str(workdir),
        player_id=player_id,
        command_type="BUILD",
        payload={"village_id": village_id, "building": "farm", "level": 1},
        client_request_id="test_10min_build_farm",
    )
    for _ in range(10):
        run_tick(str(workdir), contract_path)

    write_command(
        str(workdir),
        player_id=player_id,
        command_type="BUILD",
        payload={"village_id": village_id, "building": "barracks", "level": 1},
        client_request_id="test_10min_build_barracks",
    )
    for _ in range(10):
        run_tick(str(workdir), contract_path)

    write_command(
        str(workdir),
        player_id=player_id,
        command_type="BUILD",
        payload={"village_id": village_id, "building": "warehouse", "level": 1},
        client_request_id="test_10min_build_warehouse",
    )
    for _ in range(10):
        run_tick(str(workdir), contract_path)

    write_command(
        str(workdir),
        player_id=player_id,
        command_type="TRAIN",
        payload={"village_id": village_id, "unit": "militia", "count": 10},
        client_request_id="test_10min_train_militia",
    )
    for _ in range(5):
        run_tick(str(workdir), contract_path)

    write_command(
        str(workdir),
        player_id=player_id,
        command_type="TRAIN",
        payload={"village_id": village_id, "unit": "archer", "count": 5},
        client_request_id="test_10min_train_archer",
    )
    for _ in range(5):
        run_tick(str(workdir), contract_path)

    write_command(
        str(workdir),
        player_id=player_id,
        command_type="TRAIN",
        payload={"village_id": village_id, "unit": "scout", "count": 5},
        client_request_id="test_10min_train_scout",
    )
    for _ in range(5):
        run_tick(str(workdir), contract_path)

    villages_doc = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    npc_village_id = None
    for vid, vv in (villages_doc.get("villages") or {}).items():
        if isinstance(vv, dict) and str(vv.get("owner_id", "")).startswith("npc_"):
            npc_village_id = vid
            break
    assert npc_village_id, "NPC village should exist"

    write_command(
        str(workdir),
        player_id=player_id,
        command_type="ATTACK",
        payload={
            "from_village_id": village_id,
            "to_village_id": npc_village_id,
            "troops": {"militia": 5, "archer": 2},
        },
        client_request_id="test_10min_attack_t1",
    )
    for _ in range(30):
        run_tick(str(workdir), contract_path)
