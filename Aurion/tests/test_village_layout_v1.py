import json

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_found_village_creates_layout_and_fixed_pads(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    (wd / "contract.json").write_text("{}", encoding="utf-8")

    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    villages = _read(wd / "villages.json")
    vmap = villages.get("villages") or {}
    assert isinstance(vmap, dict) and vmap
    vid = None
    v = None
    for v_id, vv in sorted(vmap.items()):
        if isinstance(vv, dict) and vv.get("owner_id") == "tg_1":
            vid = v_id
            v = vv
            break
    assert vid is not None and isinstance(v, dict)

    layout = v.get("layout")
    assert isinstance(layout, dict)
    assert layout.get("schema") == "village_layout_v1"
    fixed = layout.get("fixed")
    assert isinstance(fixed, dict)
    assert fixed.get("hq") == "pad_hq"
    placements = layout.get("placements")
    assert isinstance(placements, dict)
    # hq is always placed
    assert placements.get("hq") == "pad_hq"


def test_build_assigns_slot_and_persists_in_layout(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    (wd / "contract.json").write_text("{}", encoding="utf-8")

    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    villages = _read(wd / "villages.json")
    vid = None
    for v_id, vv in sorted((villages.get("villages") or {}).items()):
        if isinstance(vv, dict) and vv.get("owner_id") == "tg_1":
            vid = v_id
            break
    assert vid is not None

    write_command(
        str(wd),
        "tg_1",
        "VILLAGE_BUILD_START",
        {"village_id": vid, "building": "lumberyard"},
        client_request_id="b1",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    villages2 = _read(wd / "villages.json")
    v = villages2["villages"][vid]
    layout = v.get("layout")
    assert isinstance(layout, dict) and layout.get("schema") == "village_layout_v1"
    placements = layout.get("placements")
    assert isinstance(placements, dict)
    assert placements.get("lumberyard") == "pad_lumberyard"


def test_play_html_splits_resource_fields_and_village_center():
    from tests.play_client_src import play_client_js

    play = play_client_js()
    assert "FIELD_ORDER" in play
    assert "CENTER_ORDER" in play
    assert "selectBuildingPlot" in play
    assert "renderBuildingInspector" in play
    assert "isoField" in play
