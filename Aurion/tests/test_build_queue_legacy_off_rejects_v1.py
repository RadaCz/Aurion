from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _get_tile_explain(*, port: int, player_id: str, x: int, y: int):
    st, data, _hdrs = http_json(
        "127.0.0.1",
        port,
        "GET",
        f"/api/game/map/tile_explain?player_id={player_id}&x={int(x)}&y={int(y)}",
    )
    assert st == 200
    assert isinstance(data, dict)
    return data


def _get_first_village_id(workdir: Path) -> str:
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    vmap = villages.get("villages") if isinstance(villages, dict) else None
    assert isinstance(vmap, dict)
    for vid, v in vmap.items():
        if isinstance(v, dict) and v.get("owner_id") == "tg_1":
            return str(vid)
    raise AssertionError("no village")


def test_build_queue_legacy_off_rejects_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.delenv("AURION_ALLOW_LEGACY_BUILD", raising=False)
    monkeypatch.delenv("AURION_DISABLE_LEGACY_BUILD", raising=False)
    monkeypatch.setenv("AURION_DISABLE_LEGACY_BUILD", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    seed_demo(str(wd))

    contract = str(wd / "contract.json")
    (wd / "contract.json").write_text("{}", encoding="utf-8")

    vid = _get_first_village_id(wd)

    # Build section exists even when legacy gate is off (canonical panel).
    run_tick(str(wd), contract_path=contract)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    sections = panel.get("sections")
    assert isinstance(sections, list)
    assert "build" in [s.get("kind") for s in sections if isinstance(s, dict)]

    # BUILD must be rejected with reason legacy_disabled.
    write_command(str(wd), "tg_1", "BUILD", {"village_id": vid, "building": "lumberyard"}, client_request_id="tx1")
    run_tick(str(wd), contract_path=contract)
    events = (wd / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert any('"COMMAND_REJECTED"' in ln and '"legacy_disabled"' in ln for ln in events)

    # Canonical command must work even when legacy BUILD is disabled.
    tx2 = "tx2"
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "lumberyard"}, client_request_id=tx2)
    run_tick(str(wd), contract_path=contract)
    assert (wd / "reports" / f"build_start_{vid}_{tx2}.json").exists()

