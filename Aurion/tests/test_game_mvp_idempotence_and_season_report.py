import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick, _append_jsonl

def _read(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))

def test_idempotence_duplicate_build_is_noop(tmp_path):
    wd = tmp_path/"gw"
    init_workdir(str(wd), seed=1)

    contract = str(Path(__file__).parent.parent/"game/contracts/game_contract_v0.json")

    # Tick 0: create village
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"c1","tick":0,"player_id":"p1","type":"FOUND_VILLAGE","client_request_id":"r1","payload":{"x":1,"y":1,"name":"A"}})
    run_tick(str(wd), contract_path=contract)

    villages = _read(wd/"villages.json")
    vid = next(vid for vid, v in (villages["villages"] or {}).items() if isinstance(v, dict) and v.get("owner_id")=="p1")

    # Tick 1: build twice with same client_request_id
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"c2","tick":1,"player_id":"p1","type":"VILLAGE_BUILD_START","client_request_id":"r2","payload":{"village_id":vid,"building":"hq","level":1}})
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"c3","tick":1,"player_id":"p1","type":"VILLAGE_BUILD_START","client_request_id":"r2","payload":{"village_id":vid,"building":"hq","level":1}})
    run_tick(str(wd), contract_path=contract)

    villages2 = _read(wd/"villages.json")
    v = villages2["villages"][vid]
    a = v.get("build_active")
    assert isinstance(a, dict) and a.get("active") is True
    # duplicate client_request_id must not enqueue twice
    q = v.get("build_queue") or []
    assert len(q) == 0

def test_season_cadence_generates_epoch_report_with_proof(tmp_path):
    wd = tmp_path/"gw"
    init_workdir(str(wd), seed=1, season_length_ticks=1)

    contract = str(Path(__file__).parent.parent/"game/contracts/game_contract_v0.json")
    r = run_tick(str(wd), contract_path=contract)
    assert r["status"] == "ok"

    rep_files = sorted([p.name for p in (wd/"reports").glob("epoch_report_*.json")])
    assert rep_files, "epoch report missing"

    rep = _read((wd/"reports")/rep_files[0])
    assert rep.get("schema") == "epoch_report_v0"
    assert rep.get("proof", {}).get("proof_path"), "proof_path missing"
    assert rep.get("proof", {}).get("proof_sha256"), "proof_sha256 missing"
