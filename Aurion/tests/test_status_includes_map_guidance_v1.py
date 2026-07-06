"""Status summary must include server-authoritative map guidance (no leaks)."""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.status_cli import read_status_summary
from game.mvp.tick_runner import init_workdir, run_tick


def test_status_includes_map_guidance_v1(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=100)

    # contract.json is required by tick runner in this repo layout.
    contract_path = wd / "contract.json"
    contract_path.write_text(json.dumps({}), encoding="utf-8")

    # Register player.
    write_command(
        str(wd),
        player_id="p1",
        command_type="REGISTER",
        payload={"nickname": "P1", "village_name": "V1", "x": 5, "y": 5},
        client_request_id="test_status_map_guidance_register",
    )
    run_tick(str(wd), contract_path=str(contract_path))

    st = read_status_summary(str(wd), "p1")
    mg = st.get("map_guidance")
    assert isinstance(mg, dict)
    assert mg.get("schema") == "map_guidance_v1"

    # In a fresh world the recommendation is allowed to be None, but when present it must be stable.
    rt = mg.get("recommended_target")
    if rt is not None:
        assert isinstance(rt, dict)
        assert isinstance(rt.get("kind"), str)
        tile = rt.get("tile")
        assert isinstance(tile, dict)
        assert isinstance(tile.get("x"), int)
        assert isinstance(tile.get("y"), int)
        rcs = rt.get("reason_codes")
        assert isinstance(rcs, list)
