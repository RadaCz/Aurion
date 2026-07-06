import json

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def _get_first_village_id(workdir) -> str:
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    vmap = villages.get("villages") if isinstance(villages, dict) else None
    assert isinstance(vmap, dict)
    for vid, v in vmap.items():
        if isinstance(v, dict) and v.get("owner_id") == "tg_1":
            return str(vid)
    raise AssertionError("no village for tg_1")


def test_legacy_build_maps_to_village_build_start_semantics_v1(tmp_path, monkeypatch) -> None:
    # Enable legacy BUILD
    monkeypatch.setenv("AURION_DISABLE_LEGACY_BUILD", "0")
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    seed_demo(str(wd))

    contract = str(wd / "contract.json")
    (wd / "contract.json").write_text("{}", encoding="utf-8")

    vid = _get_first_village_id(wd)

    # Legacy BUILD must enter the same canonical pipeline and produce the same SSOT shapes.
    write_command(str(wd), "tg_1", "BUILD", {"village_id": vid, "building": "warehouse"}, client_request_id="tx_legacy_1")
    run_tick(str(wd), contract_path=contract)

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = villages["villages"][vid]
    active = v.get("build_active")
    assert isinstance(active, dict)
    assert bool(active.get("active")) is True
    assert str(active.get("building") or "") == "warehouse"
    assert int(active.get("level_to") or active.get("to_level") or 0) >= 1
    assert str(active.get("tx_id") or "") == "tx_legacy_1"

    # Report name and schema must match canonical contract.
    rep = wd / "reports" / f"build_start_{vid}_tx_legacy_1.json"
    assert rep.exists()
    rep_doc = json.loads(rep.read_text(encoding="utf-8"))
    assert rep_doc.get("schema") == "build_start_report_v1"
    assert rep_doc.get("building") == "warehouse"
    assert rep_doc.get("tx_id") == "tx_legacy_1"
