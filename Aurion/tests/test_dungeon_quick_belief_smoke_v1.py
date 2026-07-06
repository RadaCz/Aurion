from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.smoke, pytest.mark.belief, pytest.mark.t1]

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_generator import _poi_at

def _set_player_xy(workdir: Path, player_id: str, x: int, y: int) -> None:
    players_p = workdir / "players.json"
    doc = _read_json(players_p)
    if not isinstance(doc, dict):
        doc = {}
    doc.setdefault("players", {})
    ps = doc.get("players")
    if not isinstance(ps, dict):
        ps = {}
        doc["players"] = ps
    pstate = ps.get(player_id)
    if not isinstance(pstate, dict):
        pstate = {"name": player_id}
        ps[player_id] = pstate
    pstate["x"] = int(x)
    pstate["y"] = int(y)
    players_p.write_text(json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def _append_jsonl(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")

def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))

def _find_dungeon_coords(seed: int = 1) -> tuple[int, int]:
    # Keep this bounded; this is a smoke test, not a full map scan proof.
    for dx in range(-30, 31):
        for dy in range(-30, 31):
            poi = _poi_at(seed, dx, dy)
            if isinstance(poi, dict) and poi.get("type") == "dungeon":
                return dx, dy
    raise AssertionError("no dungeon POI found in quick range")

def test_dungeon_quick_belief_smoke_creates_report_or_rejects_with_reason(tmp_path: Path) -> None:
    """Player-belief smoke: a dungeon command must produce a visible artifact or explicit rejection."""

    wd = tmp_path / "workdir"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd))
    seed_demo(str(wd))

    # Ensure minimal troops exist (some demo seeds may start low).
    villages_p = wd / "villages.json"
    vdoc = _read_json(villages_p)
    assert isinstance(vdoc, dict)
    v = vdoc.get("villages", {}).get("v_001")
    assert isinstance(v, dict)
    v.setdefault("troops", {})
    troops = v["troops"]
    assert isinstance(troops, dict)
    troops["militia"] = max(int(troops.get("militia") or 0), 6)
    villages_p.write_text(json.dumps(vdoc, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")

    x, y = _find_dungeon_coords(1)
    _set_player_xy(wd, "tg_1", x, y)

    cmd = {
        "id": "smk_d1",
        "type": "DUNGEON_ENTER",
        "player_id": "tg_1",
        "payload": {
            "hero_id": "hero_tg_1",
            "x": x,
            "y": y,
            "village_id": "v_001",
            "squad": {"militia": 3, "archer": 0},
            "tactic": "raid",
        },
    }
    w = _read_json(wd / "world.json")
    assert isinstance(w, dict)
    cmd["tick"] = int(w.get("tick") or 0)
    _append_jsonl(wd / "commands.jsonl", cmd)

    # One tick should process enter or reject it.
    result = run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    processed = int((result or {}).get("commands_processed") or 0)
    assert processed >= 1

    # Belief artifact: either a dungeon run exists, or an explicit rejection event exists.
    evs = (wd / "events.jsonl").read_text(encoding="utf-8") if (wd / "events.jsonl").exists() else ""
    has_reject = "COMMAND_REJECTED" in evs

    if (wd / "dungeons.json").exists():
        ddoc = _read_json(wd / "dungeons.json")
        assert isinstance(ddoc, dict)
        items = ddoc.get("items")
        assert isinstance(items, list)
        # If a run exists, it must have an id.
        if items:
            assert isinstance(items[0], dict)
            assert items[0].get("dungeon_id")
            return

    assert has_reject, "Dungeon enter must either create a run or emit COMMAND_REJECTED"
