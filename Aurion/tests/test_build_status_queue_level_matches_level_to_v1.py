from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.economy_costs import build_cost
from game.mvp.status_cli import read_status_summary
from game.mvp.tick_runner import init_workdir, run_tick


def _find_player_village_id(workdir: Path, player_id: str) -> str:
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    vmap = villages.get("villages") if isinstance(villages, dict) else None
    assert isinstance(vmap, dict)
    for vid, v in vmap.items():
        if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id):
            return str(vid)
    raise AssertionError("no village")


def test_build_status_queue_level_matches_level_to_v1(tmp_path: Path) -> None:
    """Status summary must not default build queue level to 0 when SSOT uses level_to/to_level."""
    wd = tmp_path / "workdir"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract_path = wd / "contract.json"
    contract_path.write_text("{}", encoding="utf-8")

    # Register player -> creates a village.
    write_command(
        str(wd),
        player_id="p1",
        command_type="REGISTER",
        payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
        client_request_id="tx_reg",
    )
    run_tick(str(wd), contract_path=str(contract_path))

    vid = _find_player_village_id(wd, "p1")

    # Ensure enough resources for first warehouse build.
    costs = build_cost("warehouse", 1)
    assert isinstance(costs, dict) and sum(int(v or 0) for v in costs.values()) > 0

    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vmap = villages_doc.get("villages")
    assert isinstance(vmap, dict)
    v = vmap.get(vid)
    assert isinstance(v, dict)
    v["resources"] = {
        "wood": int(costs.get("wood", 0) or 0) + 100,
        "clay": int(costs.get("clay", 0) or 0) + 100,
        "iron": int(costs.get("iron", 0) or 0) + 100,
        "food": int(costs.get("food", 0) or 0) + 100,
    }
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    # Start build.
    write_command(
        str(wd),
        player_id="p1",
        command_type="VILLAGE_BUILD_START",
        payload={"village_id": vid, "building": "warehouse"},
        client_request_id="tx_build_1",
    )
    run_tick(str(wd), contract_path=str(contract_path))

    status = read_status_summary(str(wd), "p1")
    queues = status.get("queues")
    assert isinstance(queues, dict)
    build_q = queues.get("build")
    assert isinstance(build_q, list)
    assert len(build_q) >= 1

    job0 = build_q[0]
    assert isinstance(job0, dict)
    assert str(job0.get("building") or "") == "warehouse"
    assert int(job0.get("level") or 0) == 1
