from __future__ import annotations
import pytest

pytestmark = [pytest.mark.e2e]

import json
from pathlib import Path

def test_game_happy_path_generates_report_and_replay(tmp_path: Path) -> None:
    """End-to-end human loop (no manual JSON edits).

    This test is intentionally small but high-ROI:
    - ensure villages
    - build
    - train
    - attack
    - prove a battle report exists and points to a replay file
    """

    # Local imports (repo root is already on sys.path in tests)
    from game.mvp.tick_runner import init_workdir, run
    from game.client_writer import write_command, ensure_player_and_village

    workdir = tmp_path / "wd"
    workdir.mkdir(parents=True, exist_ok=True)

    init_workdir(str(workdir), seed=1)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    # Ensure A + B
    ensure_player_and_village(str(workdir), "web_alice", player_name="Alice", village_name="A", client_request_id="t_hp_a")
    ensure_player_and_village(str(workdir), "web_bob", player_name="Bob", village_name="B", client_request_id="t_hp_b")
    run(str(workdir), contract_path=contract, ticks=1)

    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    vmap = villages.get("villages") or {}
    a_vids = sorted([vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "web_alice"])
    b_vids = sorted([vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "web_bob"])
    assert a_vids and b_vids

    a_v = a_vids[0]
    b_v = b_vids[0]

    # VILLAGE_BUILD_START farm lvl1
    write_command(str(workdir), "web_alice", "VILLAGE_BUILD_START", {"village_id": a_v, "building": "farm"}, client_request_id="t_build")
    run(str(workdir), contract_path=contract, ticks=5)

    # TRAIN militia 5
    write_command(str(workdir), "web_alice", "TRAIN", {"village_id": a_v, "unit": "militia", "count": 5}, client_request_id="t_train")
    run(str(workdir), contract_path=contract, ticks=3)

    # ATTACK
    write_command(
        str(workdir),
        "web_alice",
        "ATTACK",
        {"from_village_id": a_v, "to_village_id": b_v, "troops": {"militia": 5}},
        client_request_id="t_attack",
    )
    run(str(workdir), contract_path=contract, ticks=6)

    reports_dir = workdir / "reports"
    assert reports_dir.exists()
    battle_reports = sorted([p for p in reports_dir.glob("battle_*.json")])
    assert battle_reports, "expected at least one battle report"

    rep = json.loads(battle_reports[-1].read_text(encoding="utf-8"))
    replay_ref = rep.get("replay_ref") or (rep.get("report") or {}).get("replay_ref") or {}
    replay_path = replay_ref.get("path")
    assert replay_path, "battle report should reference replay_ref.path"

    replay_file = (workdir / str(replay_path)).resolve()
    assert replay_file.exists(), f"expected replay file to exist: {replay_file}"
