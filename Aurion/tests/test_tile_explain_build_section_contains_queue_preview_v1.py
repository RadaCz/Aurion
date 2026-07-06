from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.status_cli import read_status_summary
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests.test_tile_explain_village_panel_v1 import _get_tile_explain, _register_player


def _set_player_resources_high(*, wd: Path, owner_id: str, value: int = 999999) -> str:
    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    villages = villages_doc.get("villages")
    assert isinstance(villages, dict)
    vid = ""
    for k, v in villages.items():
        if isinstance(v, dict) and v.get("owner_id") == owner_id:
            vid = str(k)
            break
    assert vid
    v = villages[vid]
    assert isinstance(v, dict)
    v["resources"] = {"wood": value, "clay": value, "iron": value, "food": value}
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return vid


def test_tile_explain_build_section_contains_queue_preview_v1(tmp_path: Path) -> None:
    """Product contract: tile_explain build section includes deterministic top-3 FIFO queue preview."""
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    # Register player via API so map/tile_explain is available.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="reg_1")
    run_tick(str(wd), contract_path=contract)

    # Ensure plenty of resources.
    village_id = _set_player_resources_high(wd=wd, owner_id="p1")

    # Write one active build then 5 queued builds, and process them in a single tick.
    # This avoids the active job completing and consuming the queue before tile_explain is fetched.
    write_command(
        str(wd),
        player_id="p1",
        command_type="VILLAGE_BUILD_START",
        payload={"village_id": village_id, "building": "warehouse"},
        client_request_id="tx_active_1",
    )

    buildings = ["farm", "hq", "barracks", "granary", "smithy"]
    for i, b in enumerate(buildings, start=1):
        write_command(
            str(wd),
            player_id="p1",
            command_type="VILLAGE_BUILD_START",
            payload={"village_id": village_id, "building": b},
            client_request_id=f"tx_q_{i}",
        )

    run_tick(str(wd), contract_path=contract)

    # Fetch tile_explain and inspect build section queue_preview.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p1", x=0, y=0)

    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    assert panel.get("schema") == "village_panel_v2"
    sections = panel.get("sections")
    assert isinstance(sections, list)
    build_sec = [s for s in sections if isinstance(s, dict) and s.get("kind") == "build"][0]

    qp = build_sec.get("queue_preview")
    assert isinstance(qp, list)
    assert len(qp) == 3

    # FIFO top-3 queued items (exclude the active job).
    expected_top3 = buildings[:3]
    got = [str(it.get("building_key") or "") for it in qp if isinstance(it, dict)]
    assert got == expected_top3

    # Each preview item includes required fields.
    for it in qp:
        assert isinstance(it, dict)
        assert isinstance(it.get("human_hint"), str) and str(it.get("human_hint") or "").strip()
        assert int(it.get("finish_tick") or 0) >= 0
        assert int(it.get("duration_ticks") or 0) >= 0
        # Level must be expressed as level_to/to_level (never implicit 0).
        assert int(it.get("level_to") or it.get("to_level") or 0) > 0

    # Sanity: status summary exists (player-facing loop has artifacts).
    status = read_status_summary(str(wd), "p1")
    assert isinstance(status, dict)
