import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run


def test_build_legacy_maps_to_canonical_build_start_v1(tmp_path: Path, monkeypatch) -> None:
    # Legacy BUILD is a pure alias when explicitly enabled.
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "1")
    monkeypatch.delenv("AURION_DISABLE_LEGACY_BUILD", raising=False)

    wd = str(tmp_path / "wd")
    init_workdir(wd)
    seed_demo(wd)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    tx = "tx_build_1"
    payload = {"village_id": "v_001", "building": "hq"}

    write_command(wd, "tg_1", "BUILD", payload, client_request_id=tx)
    run(wd, contract, ticks=1)

    vdoc = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    v = vdoc.get("villages", {}).get("v_001")
    assert isinstance(v, dict)
    a = v.get("build_active")
    assert isinstance(a, dict)
    assert a.get("active") is True
    assert str(a.get("tx_id") or "") == tx
    assert str(a.get("building") or "") == "hq"

    rp = Path(wd) / "reports" / f"build_start_v_001_{tx}.json"
    assert rp.exists()
    rdoc = json.loads(rp.read_text(encoding="utf-8"))
    assert rdoc.get("schema") == "build_start_report_v1"
    assert rdoc.get("tx_id") == tx
