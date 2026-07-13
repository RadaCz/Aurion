"""Multi-Village Phase 1, Task 2 (owner-approved 2026-07-13): read layer must
return a player's FULL list of owned villages plus which one is "active"
(selectable, default first) -- not silently discard everything past
owned_ids[0]. Conquest already lets a player own 2 villages today (see
test_village_conquest_v1.py); before this fix, read_status_summary hid the
second one from the player entirely.

Golden/determinism guardrail: a single-village player must see byte-identical
`village`/`village_id` output to before this change (default-first selection
unchanged) -- covered by test_game_golden_baseline.py, run separately.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.status_cli import read_status_summary
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.http_client import http_json
from tests._helpers.game_api_server import start_game_api_server

pytestmark = [pytest.mark.product]


def _read(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _write(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def _two_village_owner_workdir(tmp_path: Path) -> tuple[str, str, str]:
    """Registers p1 and p2, then reassigns p2's village to p1 -- the same
    end-state conquest already produces, without needing the full war flow.
    Returns (workdir, p1_first_village_id, p1_second_village_id)."""
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"

    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "Home", "x": 0, "y": 0}, client_request_id="r1")
    write_command(str(wd), "p2", "REGISTER", {"nickname": "P2", "village_name": "Conquered", "x": 5, "y": 5}, client_request_id="r2")
    run_tick(str(wd), contract_path=str(contract_path))

    vdoc = _read(wd / "villages.json")
    vmap = vdoc["villages"]
    v1 = next(vid for vid, v in vmap.items() if v.get("owner_id") == "p1")
    v2 = next(vid for vid, v in vmap.items() if v.get("owner_id") == "p2")
    vmap[v2]["owner_id"] = "p1"
    _write(wd / "villages.json", vdoc)
    return str(wd), v1, v2


def test_status_lists_all_owned_villages(tmp_path: Path) -> None:
    wd, v1, v2 = _two_village_owner_workdir(tmp_path)
    status = read_status_summary(wd, "p1")
    ids = {v["id"] for v in status.get("villages") or []}
    assert ids == {v1, v2}, f"status must list both owned villages, got {ids}"


def test_status_defaults_active_village_to_first(tmp_path: Path) -> None:
    wd, v1, v2 = _two_village_owner_workdir(tmp_path)
    status = read_status_summary(wd, "p1")
    expected_first = sorted([v1, v2])[0]
    assert status["village_id"] == expected_first
    assert status["village"]["id"] == expected_first


def test_status_selects_requested_active_village(tmp_path: Path) -> None:
    wd, v1, v2 = _two_village_owner_workdir(tmp_path)
    non_default = sorted([v1, v2])[1]
    status = read_status_summary(wd, "p1", active_village_id=non_default)
    assert status["village_id"] == non_default
    assert status["village"]["id"] == non_default
    # Sub-builders keyed off the active village must follow the selection.
    assert status["village"]["x"] == _read(Path(wd) / "villages.json")["villages"][non_default]["x"]


def test_status_ignores_invalid_active_village_selector(tmp_path: Path) -> None:
    wd, v1, v2 = _two_village_owner_workdir(tmp_path)
    status = read_status_summary(wd, "p1", active_village_id="not_a_real_village")
    expected_first = sorted([v1, v2])[0]
    assert status["village_id"] == expected_first


def test_status_single_village_player_unaffected(tmp_path: Path) -> None:
    wd = tmp_path / "wd_single"
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "Home", "x": 0, "y": 0}, client_request_id="r1")
    run_tick(str(wd), contract_path=str(contract_path))

    status = read_status_summary(str(wd), "p1")
    assert len(status.get("villages") or []) == 1
    assert status["villages"][0]["id"] == status["village_id"]


def test_api_status_endpoint_accepts_village_id_selector(tmp_path: Path) -> None:
    wd, v1, v2 = _two_village_owner_workdir(tmp_path)
    non_default = sorted([v1, v2])[1]
    with start_game_api_server(workdir=wd) as (_httpd, port):
        st, obj, _hdrs = http_json("127.0.0.1", port, "GET", f"/api/game/status?player_id=p1&village_id={non_default}")
        assert st == 200
        assert obj["village_id"] == non_default
        ids = {v["id"] for v in obj.get("villages") or []}
        assert ids == {v1, v2}
