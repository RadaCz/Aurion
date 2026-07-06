"""KROK 52: 10-minute play simulation test.

This test verifies that the game is playable for a sustained period
without breaking invariants (negative resources, missing reports, etc.).
"""

import json
from pathlib import Path
from typing import Any, Dict

import pytest


from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.status_cli import read_status_summary


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    """Initialize a deterministic workdir for the test."""
    wd = tmp_path / "play_10min"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    return wd



@pytest.mark.smoke
@pytest.mark.t1
def test_play_quick_smoke_minimal_loop(workdir: Path) -> None:
    """Quick player-belief smoke: register + small build + one attack command processed."""
    player_id = "test_player_quick"
    contract_path = str(workdir / "contract.json")
    Path(contract_path).write_text(json.dumps({}), encoding="utf-8")

    write_command(
        str(workdir),
        player_id=player_id,
        command_type="REGISTER",
        payload={"nickname": "Quick", "village_name": "QuickVille", "x": 0, "y": 0},
        client_request_id="quick_register",
    )
    res = run_tick(str(workdir), contract_path)
    assert int((res or {}).get("commands_processed") or 0) >= 1

    status = read_status_summary(str(workdir), player_id)
    village_id = status.get("village_id")
    assert village_id, "Village should be created"

    write_command(
        str(workdir),
        player_id=player_id,
        command_type="VILLAGE_BUILD_START",
        payload={"village_id": village_id, "building": "farm", "level": 1},
        client_request_id="quick_build_farm",
    )
    # small completion window
    processed = 0
    for _ in range(6):
        r = run_tick(str(workdir), contract_path)
        processed += int((r or {}).get("commands_processed") or 0)
    assert processed >= 1

    # Find any NPC village and issue an attack (resolution may happen later; we only require processing)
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
        payload={"from_village_id": village_id, "to_village_id": npc_village_id, "troops": {"militia": 1}},
        client_request_id="quick_attack",
    )
    processed2 = 0
    for _ in range(12):
        r = run_tick(str(workdir), contract_path)
        processed2 += int((r or {}).get("commands_processed") or 0)
    assert processed2 >= 1

    # Reports list must be readable even if empty.
    from game.mvp.reports_cli import list_reports_for_player
    reports_doc = list_reports_for_player(str(workdir), player_id=player_id)
    if isinstance(reports_doc, dict):
        items = reports_doc.get("items", [])
    elif isinstance(reports_doc, list):
        items = reports_doc
    else:
        raise AssertionError(f"Unexpected reports return type: {type(reports_doc)}")
    assert isinstance(items, list)

