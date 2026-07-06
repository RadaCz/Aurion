from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.demo_seed import seed_demo
from game.world.map_generator import _poi_at


def _append_jsonl(p: Path, obj: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def _read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    out: list[dict] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        out.append(json.loads(line))
    return out


def _send_cmd(workdir: str, cmd: dict) -> None:
    try:
        w = json.loads((Path(workdir) / "world.json").read_text(encoding="utf-8"))
        cur = int((w.get("tick") if isinstance(w, dict) else 0) or 0)
    except (json.JSONDecodeError, ValueError, TypeError, FileNotFoundError, OSError):
        cur = 0
    cmd["tick"] = cur
    _append_jsonl(Path(workdir) / "commands.jsonl", cmd)


def _run_ticks(workdir: str, n: int) -> None:
    for _ in range(n):
        run_tick(workdir, contract_path="game/CANON_GAME_CORE.md")


def _find_dungeon_coords(seed: int = 1) -> tuple[int, int]:
    for dx in range(-50, 51):
        for dy in range(-50, 51):
            poi = _poi_at(seed, dx, dy)
            if poi and poi.get("type") == "dungeon":
                return dx, dy
    raise AssertionError("no dungeon POI found in range")


def _set_player_xy(workdir: str, player_id: str, x: int, y: int) -> None:
    players_p = Path(workdir) / "players.json"
    doc = json.loads(players_p.read_text(encoding="utf-8"))
    doc.setdefault("players", {})
    ps = doc["players"]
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


def _prep_workdir(tmp_path: Path) -> str:
    tmp_path.mkdir(parents=True, exist_ok=True)
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)
    # ensure troops exist for squad binding
    villages_p = Path(wd) / "villages.json"
    vdoc = json.loads(villages_p.read_text(encoding="utf-8"))
    v = vdoc.get("villages", {}).get("v_001")
    assert isinstance(v, dict)
    v.setdefault("troops", {})
    v["troops"]["militia"] = 10
    v["troops"]["archer"] = int(v["troops"].get("archer", 0) or 0)
    villages_p.write_text(json.dumps(vdoc, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    _send_cmd(wd, {"id": "h1", "type": "HERO_CREATE", "player_id": "tg_1", "payload": {"class": "warrior"}})
    _run_ticks(wd, 1)
    return wd


def _run_dungeon_to_resolve(workdir: str, *, choice: str = "A") -> dict:
    x, y = _find_dungeon_coords(1)
    _set_player_xy(workdir, "tg_1", x, y)
    _send_cmd(
        workdir,
        {
            "id": "d1",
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
        },
    )
    _run_ticks(workdir, 1)
    evs = _read_jsonl(Path(workdir) / "events.jsonl")
    entered = [e for e in evs if e.get("type") == "DUNGEON_ENTERED"]
    assert entered
    dungeon_id = entered[-1]["payload"]["dungeon_id"]
    doc = json.loads((Path(workdir) / "dungeons.json").read_text(encoding="utf-8"))
    run = [it for it in doc.get("items") if it.get("dungeon_id") == dungeon_id][0]
    eta = int(run.get("eta_tick") or 0)
    world = json.loads((Path(workdir) / "world.json").read_text(encoding="utf-8"))
    cur = int(world.get("tick") or 0)
    if eta > cur:
        _run_ticks(workdir, eta - cur)

    # choose until resolved (max safety loop)
    for i in range(8):
        _send_cmd(workdir, {"id": f"c{i}", "type": "DUNGEON_CHOOSE", "player_id": "tg_1", "payload": {"dungeon_id": dungeon_id, "choice": choice}})
        _run_ticks(workdir, 1)
        doc = json.loads((Path(workdir) / "dungeons.json").read_text(encoding="utf-8"))
        run = [it for it in doc.get("items") if it.get("dungeon_id") == dungeon_id][0]
        if run.get("status") == "RESOLVED":
            break
    report_p = Path(workdir) / "reports" / f"dungeon_{dungeon_id}.json"
    assert report_p.exists()
    report = json.loads(report_p.read_text(encoding="utf-8"))
    return {"dungeon_id": dungeon_id, "report": report, "coords": (x, y)}


def test_dungeon_cooldown_enforced_no_bypass(tmp_path: Path) -> None:
    wd = _prep_workdir(tmp_path / "w")
    res = _run_dungeon_to_resolve(wd)
    x, y = res["coords"]
    poi_state = json.loads((Path(wd) / "poi_state.json").read_text(encoding="utf-8"))
    pk = f"{x},{y}"
    cd = int((poi_state.get("items") or {}).get(pk, {}).get("cooldown_until_tick") or 0)
    world = json.loads((Path(wd) / "world.json").read_text(encoding="utf-8"))
    assert cd > int(world.get("tick") or 0)
    _send_cmd(
        wd,
        {
            "id": "d2",
            "type": "DUNGEON_ENTER",
            "player_id": "tg_1",
            "payload": {"hero_id": "hero_tg_1", "x": x, "y": y, "village_id": "v_001", "squad": {"militia": 1, "archer": 0}},
        },
    )
    _run_ticks(wd, 1)
    evs = _read_jsonl(Path(wd) / "events.jsonl")
    rej = [e for e in evs if e.get("type") == "DUNGEON_REJECTED"]
    assert rej
    assert rej[-1]["payload"]["code"] == "POI_COOLDOWN"


def test_dungeon_rewards_go_through_ledger(tmp_path: Path) -> None:
    wd = _prep_workdir(tmp_path / "w")
    res = _run_dungeon_to_resolve(wd)
    dungeon_id = res["dungeon_id"]
    evs = _read_jsonl(Path(wd) / "events.jsonl")
    resolved = [e for e in evs if e.get("type") == "DUNGEON_RESOLVED" and e.get("payload", {}).get("dungeon_id") == dungeon_id]
    assert resolved
    payload = resolved[-1]["payload"]
    assert isinstance(payload.get("effects"), dict)
    effects = payload["effects"]

    heroes = json.loads((Path(wd) / "heroes.json").read_text(encoding="utf-8"))
    hero = next(h for h in heroes.get("items") or [] if h.get("hero_id") == "hero_tg_1")
    inv = hero.get("inventory") or []
    item_ids = {i.get("item_id") for i in inv if isinstance(i, dict)}
    for it in effects.get("items") or []:
        assert it.get("item_id") in item_ids

    villages = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    v = villages.get("villages", {}).get("v_001")
    loot = effects.get("loot") or {}
    if isinstance(v, dict):
        for k in ("wood", "clay"):
            if k in loot:
                assert int(v.get("resources", {}).get(k) or 0) >= int(loot.get(k) or 0)


def test_dungeon_losses_apply_and_persist(tmp_path: Path) -> None:
    wd = _prep_workdir(tmp_path / "w")
    res = _run_dungeon_to_resolve(wd)
    report = res["report"]
    losses = report.get("squad_losses") or {}
    villages = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    v = villages.get("villages", {}).get("v_001")
    assert isinstance(v, dict)
    troops = v.get("troops") or {}
    assert int(troops.get("militia") or 0) <= 10 - int(losses.get("militia") or 0)
