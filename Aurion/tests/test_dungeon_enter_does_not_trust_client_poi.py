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


def test_dungeon_enter_does_not_trust_client_poi(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)

    # Ensure troops exist for squad binding (P34)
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

    # Find coords with NO POI deterministically.
    x, y = 0, 0
    if _poi_at(1, x, y) is not None:
        found = None
        for dx in range(-20, 21):
            for dy in range(-20, 21):
                if _poi_at(1, dx, dy) is None:
                    found = (dx, dy)
                    break
            if found:
                break
        assert found is not None
        x, y = found

    # Attempt to spoof POI client-side: server must ignore it and reject.
    _send_cmd(
        wd,
        {
            "id": "d1",
            "type": "DUNGEON_ENTER",
            "player_id": "tg_1",
            "payload": {
                "hero_id": "hero_tg_1",
                "x": x,
                "y": y,
                "village_id": "v_001",
                "squad": {"militia": 1, "archer": 0},
                "tactic": "raid",
                "_poi": {"type": "dungeon", "key": "ruins_01"},
            },
        },
    )
    _run_ticks(wd, 1)

    evs = _read_jsonl(Path(wd) / "events.jsonl")
    rej = [e for e in evs if e.get("type") == "DUNGEON_REJECTED"]
    assert rej, "expected DUNGEON_REJECTED event"
    assert rej[-1]["payload"]["code"] == "DUNGEON_NOT_PRESENT"
