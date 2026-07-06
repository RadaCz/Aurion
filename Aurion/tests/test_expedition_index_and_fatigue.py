from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.demo_seed import seed_demo


def _append_jsonl(p: Path, obj: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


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


def _read_events(workdir: str) -> list[dict]:
    p = Path(workdir) / "events.jsonl"
    if not p.exists():
        return []
    out: list[dict] = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        out.append(json.loads(ln))
    return out


def test_expedition_index_contains_ruins_01() -> None:
    idx = Path("game/content/expeditions/index.json")
    assert idx.exists()
    obj = json.loads(idx.read_text(encoding="utf-8"))
    keys = [it.get("key") for it in (obj.get("items") or []) if isinstance(it, dict)]
    assert "ruins_01" in keys


def test_expedition_send_invalid_key_rejected(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)
    _send_cmd(wd, {"id": "h1", "type": "HERO_CREATE", "player_id": "tg_1", "payload": {"class": "warrior"}})
    _run_ticks(wd, 1)
    _send_cmd(
        wd,
        {
            "id": "e1",
            "type": "EXPEDITION_SEND",
            "player_id": "tg_1",
            "payload": {"hero_id": "hero_tg_1", "expedition_key": "nope_404"},
        },
    )
    _run_ticks(wd, 1)
    evs = _read_events(wd)
    rej = [e for e in evs if e.get("type") == "COMMAND_REJECTED"]
    assert rej
    assert (rej[-1].get("payload") or {}).get("code") in {"EXPEDITION_KEY_INVALID", "command_rejected"}


def test_fatigue_gate_blocks_send(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)

    _send_cmd(wd, {"id": "h1", "type": "HERO_CREATE", "player_id": "tg_1", "payload": {"class": "warrior"}})
    _run_ticks(wd, 1)

    # Force fatigue to limit (default 60)
    hp = Path(wd) / "heroes.json"
    heroes = json.loads(hp.read_text(encoding="utf-8"))
    for it in heroes.get("items") or []:
        if isinstance(it, dict) and it.get("hero_id") == "hero_tg_1":
            it["fatigue"] = 60
    hp.write_text(json.dumps(heroes, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")

    _send_cmd(
        wd,
        {
            "id": "e2",
            "type": "EXPEDITION_SEND",
            "player_id": "tg_1",
            "payload": {"hero_id": "hero_tg_1", "from_village_id": "v_001", "expedition_key": "ruins_01"},
        },
    )
    _run_ticks(wd, 1)

    # No expedition should be created
    xp = Path(wd) / "expeditions.json"
    if xp.exists():
        obj = json.loads(xp.read_text(encoding="utf-8"))
        assert not (obj.get("items") or [])

    evs = _read_events(wd)
    rej = [e for e in evs if e.get("type") == "COMMAND_REJECTED"]
    assert rej
    payload = rej[-1].get("payload") or {}
    assert payload.get("code") == "HERO_TOO_TIRED"
