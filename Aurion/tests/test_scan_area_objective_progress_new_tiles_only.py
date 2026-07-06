from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run


def _read_json(path: Path, default: object) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def _write_json(path: Path, obj: object) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


def test_scan_area_objective_progress_counts_new_tiles_only(tmp_path: Path) -> None:
    workdir = tmp_path
    init_workdir(str(workdir), seed=1)
    root = Path(__file__).resolve().parents[1]
    contract = str(root / "game" / "contracts" / "game_contract_v0.json")

    # Register player + village.
    write_command(str(workdir), "p1", "REGISTER", {"nickname": "P1", "village_name": "V", "x": 0, "y": 0}, client_request_id="reg")
    run(str(workdir), contract_path=contract, ticks=1)

    # Ensure scan payer has resources.
    vdoc = _read_json(workdir / "villages.json", {"schema": "villages_v0", "villages": {}})
    assert isinstance(vdoc, dict)
    vm = vdoc.get("villages")
    assert isinstance(vm, dict)
    vid = sorted(vm.keys())[0]
    vv = vm[vid]
    assert isinstance(vv, dict)
    res = vv.get("resources")
    if not isinstance(res, dict):
        res = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
        vv["resources"] = res
    res["wood"] = int(res.get("wood") or 0) + 10
    res["food"] = int(res.get("food") or 0) + 10
    _write_json(workdir / "villages.json", vdoc)

    # Create alliance membership (minimal) so AREA_SCANNED updates alliance objectives.
    adoc = {
        "schema": "alliances_v0",
        "alliances": {"A": {"tag": "A", "members": ["p1"], "roles": {"p1": "leader"}, "objective_v1": {"progress": {}, "reward_split": {}}}},
        "member_of": {"p1": "A"},
    }
    _write_json(workdir / "alliances.json", adoc)

    # Force objective mode new_tiles.
    _write_json(workdir / "world_config.json", {"intel": {"scan_objective_mode": "new_tiles"}})

    # Scan #1 reveals tiles -> progress increments.
    write_command(str(workdir), "p1", "SCAN_AREA", {"x": 20, "y": 0, "radius": 2}, client_request_id="scan1")
    run(str(workdir), contract_path=contract, ticks=1)

    a1 = _read_json(workdir / "alliances.json", {"alliances": {}})
    assert isinstance(a1, dict)
    prog1 = (((a1.get("alliances") or {}).get("A") or {}).get("objective_v1") or {}).get("progress") or {}
    v1 = int(prog1.get("AREA_SCANNED") or 0)
    assert v1 > 0

    # Wait out cooldown (min 5 ticks).
    run(str(workdir), contract_path=contract, ticks=6)

    # Scan #2 same center -> newly==0; progress must not change.
    write_command(str(workdir), "p1", "SCAN_AREA", {"x": 20, "y": 0, "radius": 2}, client_request_id="scan2")
    run(str(workdir), contract_path=contract, ticks=1)

    a2 = _read_json(workdir / "alliances.json", {"alliances": {}})
    assert isinstance(a2, dict)
    prog2 = (((a2.get("alliances") or {}).get("A") or {}).get("objective_v1") or {}).get("progress") or {}
    v2 = int(prog2.get("AREA_SCANNED") or 0)
    assert v2 == v1
