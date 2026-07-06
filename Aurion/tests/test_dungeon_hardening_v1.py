from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.demo_seed import seed_demo
from game.world.map_generator import _poi_at


def _append_jsonl(p: Path, obj: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def _send_cmd(workdir: str, cmd: dict) -> None:
    w = json.loads((Path(workdir) / "world.json").read_text(encoding="utf-8"))
    cmd["tick"] = int(w.get("tick") or 0)
    _append_jsonl(Path(workdir) / "commands.jsonl", cmd)


def _find_tier3_coords(seed: int = 1) -> tuple[int, int]:
    for dx in range(-50, 51):
        for dy in range(-50, 51):
            poi = _poi_at(seed, dx, dy)
            if poi and poi.get("type") == "dungeon" and poi.get("key") == "cave_01":
                return dx, dy
    raise AssertionError("no tier3 dungeon found")


def _set_player_xy(workdir: str, pid: str, x: int, y: int) -> None:
    p = Path(workdir) / "players.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    players = doc.get("players") if isinstance(doc, dict) else None
    assert isinstance(players, dict)
    pl = players.get(pid)
    assert isinstance(pl, dict)
    pl["x"] = int(x)
    pl["y"] = int(y)
    p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def test_dungeon_key_conservation(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)
    # add tier3 dungeon key to SSOT inventory (items.json)
    items_p = Path(wd) / "items.json"
    if items_p.exists():
        idoc = json.loads(items_p.read_text(encoding="utf-8"))
    else:
        idoc = {"schema": "items_v1", "players": {}}
    players = idoc.get("players") if isinstance(idoc, dict) else None
    assert isinstance(players, dict)
    rec = players.get("tg_1")
    if not isinstance(rec, dict):
        rec = {"items": {}}
        players["tg_1"] = rec
    inv = rec.get("items")
    if not isinstance(inv, dict):
        inv = {}
        rec["items"] = inv
    inv["key/dungeon_t3"] = {"qty": 1}
    items_p.write_text(json.dumps(idoc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    vdoc = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    v = vdoc["villages"]["v_001"]
    v.setdefault("troops", {})["militia"] = 5
    (Path(wd) / "villages.json").write_text(json.dumps(vdoc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    x, y = _find_tier3_coords(1)
    # This test targets key consumption, not travel loop.
    _set_player_xy(wd, "tg_1", x, y)
    _send_cmd(wd, {"id":"d1","type":"DUNGEON_ENTER","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","x":x,"y":y,"village_id":"v_001","squad":{"militia":1,"archer":0}}})
    run_tick(wd, contract_path="game/CANON_GAME_CORE.md")

    idoc2 = json.loads(items_p.read_text(encoding="utf-8"))
    prec2 = idoc2.get("players", {}).get("tg_1", {})
    inv2 = prec2.get("items", {})
    slot2 = inv2.get("key/dungeon_t3")
    qty2 = int(slot2.get("qty") or 0) if isinstance(slot2, dict) else 0
    assert qty2 == 0


def test_cooldown_no_bypass_multi_cmd(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)
    vdoc = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    v = vdoc["villages"]["v_001"]
    v.setdefault("troops", {})["militia"] = 5
    (Path(wd) / "villages.json").write_text(json.dumps(vdoc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    x, y = _find_tier3_coords(1)
    # This test targets cooldown hardening, not travel loop.
    _set_player_xy(wd, "tg_1", x, y)
    poi_state = {"schema": "poi_state_v1", "schema_version": 1, "items": {f"{x},{y}": {"cooldown_until_tick": 9999, "cleared_count": 1}}}
    (Path(wd) / "poi_state.json").write_text(json.dumps(poi_state, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    _send_cmd(wd, {"id":"d1","type":"DUNGEON_ENTER","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","x":x,"y":y,"village_id":"v_001","squad":{"militia":1,"archer":0}}})
    _send_cmd(wd, {"id":"d2","type":"DUNGEON_ENTER","player_id":"tg_1","payload":{"hero_id":"hero_tg_1","x":x,"y":y,"village_id":"v_001","squad":{"militia":1,"archer":0}}})
    run_tick(wd, contract_path="game/CANON_GAME_CORE.md")
    evs = (Path(wd) / "events.jsonl").read_text(encoding="utf-8")
    assert evs.count("POI_COOLDOWN") >= 2
