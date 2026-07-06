import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.demo_seed import seed_demo
from game.client_writer import write_command
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _get_first_village_id(wd: Path) -> str:
    doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    for vid, v in (doc.get("villages") or {}).items():
        if isinstance(v, dict):
            return str(vid)
    raise AssertionError("no village found")


def _find_owned_village_id(wd: Path, player_id: str) -> str:
    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    for vid, v in (villages.get("villages") or {}).items():
        if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id):
            return str(vid)
    raise AssertionError("no owned village found")


def _get_tile_explain(*, port: int, player_id: str, x: int, y: int) -> dict:
    st, data, _hdrs = http_json(
        "127.0.0.1",
        int(port),
        "GET",
        f"/api/game/map/tile_explain?player_id={player_id}&x={int(x)}&y={int(y)}",
    )
    assert st == 200
    assert isinstance(data, dict)
    return data


def test_build_start_emits_report_and_panel_active_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    seed_demo(str(wd))

    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")
    run_tick(str(wd), contract_path=contract)

    vid = _find_owned_village_id(wd, "tg_1")
    tx = "b_tx_1"

    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "lumberyard"}, client_request_id=tx)
    run_tick(str(wd), contract_path=contract)

    rp = wd / "reports" / f"build_start_{vid}_{tx}.json"
    assert rp.exists()
    doc = json.loads(rp.read_text(encoding="utf-8"))
    assert doc.get("schema") == "build_start_report_v1"
    assert doc.get("village_id") == vid
    assert doc.get("tx_id") == tx

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = (villages.get("villages") or {}).get(vid)
    assert isinstance(v, dict)
    a = v.get("build_active")
    assert isinstance(a, dict) and a.get("active") is True
    assert str(a.get("tx_id") or "") == tx

    # Tile explain build section reflects active build.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    panel = ((data.get("village_state_hint") or {}).get("village_panel") or {})
    secs = panel.get("sections") or []
    build_secs = [s for s in secs if isinstance(s, dict) and s.get("kind") == "build"]
    assert len(build_secs) == 1
    sec = build_secs[0]
    active = sec.get("active")
    assert isinstance(active, dict)
    assert str(active.get("job_id") or "")


def test_build_finish_emits_report_and_clears_active_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")
    run_tick(str(wd), contract_path=contract)

    vid = _find_owned_village_id(wd, "tg_1")
    tx = "b_tx_2"

    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "lumberyard"}, client_request_id=tx)
    run_tick(str(wd), contract_path=contract)

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    a = villages["villages"][vid].get("build_active")
    assert isinstance(a, dict) and a.get("active") is True
    job_id = str(a.get("job_id") or "")
    ft = int(a.get("finish_tick") or 0)
    assert job_id and ft > 0

    # Run ticks until finished
    while int(json.loads((wd / "world.json").read_text(encoding="utf-8")).get("tick") or 0) <= ft:
        run_tick(str(wd), contract_path=contract)

    rp = wd / "reports" / f"build_finished_{vid}_{tx}.json"
    assert rp.exists()
    doc = json.loads(rp.read_text(encoding="utf-8"))
    assert doc.get("schema") == "build_finished_report_v1"

    villages2 = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    a2 = villages2["villages"][vid].get("build_active")
    assert isinstance(a2, dict)
    assert bool(a2.get("active")) is False


def test_build_enqueue_when_busy_v1(tmp_path, monkeypatch) -> None:
    """Second VILLAGE_BUILD_START while active must enqueue (not reject)."""
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")
    run_tick(str(wd), contract_path=contract)

    vid = _find_owned_village_id(wd, "tg_1")

    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "lumberyard"}, client_request_id="b_busy_1")
    run_tick(str(wd), contract_path=contract)

    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "clay_pit"}, client_request_id="b_busy_2")
    run_tick(str(wd), contract_path=contract)

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = villages["villages"][vid]
    assert isinstance(v.get("build_active"), dict) and v["build_active"].get("active") is True
    q = v.get("build_queue") or []
    assert isinstance(q, list) and len(q) >= 1
    assert str(q[0].get("tx_id") or "") == "b_busy_2"

