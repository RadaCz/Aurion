from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _append_npc_village(workdir: str) -> None:
    wd = Path(workdir)
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vdoc.setdefault("villages", {})
    if "npc_village_0" not in vdoc["villages"]:
        vdoc["villages"]["npc_village_0"] = {
            "name": "NPC_0",
            "owner_id": "npc_0",
            "x": 2,
            "y": 0,
            "resources": {"wood": 50, "clay": 50, "iron": 50, "food": 50},
            "buildings": {"hq": 1, "barracks": 0, "farm": 0, "scout_hut": 0},
            "troops": {"militia": 2, "archer": 0},
            "build_queue": [],
            "train_queue": [],
        }
    (wd / "villages.json").write_text(json.dumps(vdoc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def run_demo(workdir: str) -> dict:
    init_workdir(workdir, seed=1, season_length_ticks=30)
    _append_npc_village(workdir)
    # create player + village
    write_command(workdir, "demo_player", "REGISTER", {"nickname": "Demo", "village_name": "DemoVillage", "x": 0, "y": 0}, client_request_id="reg1")
    run_tick(workdir, contract_path="game/CANON_GAME_CORE.md")
    # build farm
    write_command(workdir, "demo_player", "BUILD", {"village_id": "v_001", "building": "farm"}, client_request_id="b1")
    run_tick(workdir, contract_path="game/CANON_GAME_CORE.md")
    # train units
    write_command(workdir, "demo_player", "TRAIN", {"village_id": "v_001", "unit": "militia", "count": 2}, client_request_id="t1")
    for _ in range(5):
        run_tick(workdir, contract_path="game/CANON_GAME_CORE.md")
        vdoc = json.loads((Path(workdir) / "villages.json").read_text(encoding="utf-8"))
        v = vdoc.get("villages", {}).get("v_001") or {}
        if int((v.get("troops") or {}).get("militia", 0) or 0) >= 2:
            break
    # attack npc
    write_command(workdir, "demo_player", "ATTACK", {"from_village_id": "v_001", "to_village_id": "npc_village_0", "troops": {"militia": 1}}, client_request_id="a1")
    # progress travel + resolve (wait until report appears or max ticks)
    for _ in range(30):
        run_tick(workdir, contract_path="game/CANON_GAME_CORE.md")
        if sorted((Path(workdir) / "reports").glob("battle_*.json"), key=lambda p: p.as_posix()):
            break
    reports = sorted((Path(workdir) / "reports").glob("battle_*.json"), key=lambda p: p.as_posix())
    return {"ok": True, "reports": [p.name for p in reports]}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    args = ap.parse_args()
    print(run_demo(args.workdir))
