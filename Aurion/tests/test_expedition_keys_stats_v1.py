from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.demo_seed import seed_demo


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
    # Commands must not be in the past; stamp with current world tick.
    w = json.loads((Path(workdir) / "world.json").read_text(encoding="utf-8"))
    cur = int((w.get("tick") if isinstance(w, dict) else 0) or 0)
    cmd["tick"] = cur
    _append_jsonl(Path(workdir) / "commands.jsonl", cmd)


def _run_ticks(workdir: str, n: int) -> None:
    for _ in range(n):
        run_tick(workdir, contract_path="game/CANON_GAME_CORE.md")


def test_expedition_tutorial_keyrun_mints_key_and_updates_world_stats(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd, seed=1, season_length_ticks=30)
    seed_demo(wd)

    # Ensure hero exists
    _send_cmd(wd, {"id": "h1", "type": "HERO_CREATE", "player_id": "tg_1", "payload": {"class": "warrior"}})
    _run_ticks(wd, 1)

    # Send tutorial expedition (template travel is short; tick until ARRIVED)
    _send_cmd(wd, {"id": "c1", "type": "EXPEDITION_SEND", "player_id": "tg_1", "payload": {"hero_id": "hero_tg_1", "from_village_id": "v_001", "expedition_key": "tutorial_keyrun", "travel_ticks": 0}})
    _run_ticks(wd, 2)

    exp_id = [e for e in _read_jsonl(Path(wd) / "events.jsonl") if isinstance(e, dict) and e.get("type") == "EXPEDITION_SENT"][-1]["payload"]["expedition_id"]

    # Start (after ARRIVED)
    _send_cmd(wd, {"id": "c2", "type": "EXPEDITION_START", "player_id": "tg_1", "payload": {"expedition_id": exp_id}})
    _run_ticks(wd, 1)

    # Choose through to end (template is compatible with ruins_01 ids; any choice succeeds due to low DC)
    _send_cmd(wd, {"id": "c3", "type": "EXPEDITION_CHOOSE", "player_id": "tg_1", "payload": {"expedition_id": exp_id, "choice_id": "force"}})
    _run_ticks(wd, 1)
    _send_cmd(wd, {"id": "c4", "type": "EXPEDITION_CHOOSE", "player_id": "tg_1", "payload": {"expedition_id": exp_id, "choice_id": "push"}})
    _run_ticks(wd, 1)
    _send_cmd(wd, {"id": "c5", "type": "EXPEDITION_CHOOSE", "player_id": "tg_1", "payload": {"expedition_id": exp_id, "choice_id": "open"}})
    _run_ticks(wd, 1)

    # World stats must include minted key totals
    world = json.loads((Path(wd) / "world.json").read_text(encoding="utf-8"))
    stats = world.get("stats") if isinstance(world, dict) else {}
    assert isinstance(stats, dict)
    assert int(stats.get("keys_minted_total") or 0) >= 1
    by_tier = stats.get("keys_minted_by_tier")
    assert isinstance(by_tier, dict)
    # #24: the tutorial expedition now mints a TIER-1 key (key/dungeon_t1) that opens the reachable
    # tier-1 dungeons the guided quest sends the player to — it used to mint a useless t2.
    assert int(by_tier.get("t1") or 0) >= 1

    # OPS audit must include KEY_MINTED
    kp = Path(wd) / "ops" / "keys_audit.jsonl"
    assert kp.exists()
    lines = [ln for ln in kp.read_text(encoding="utf-8").splitlines() if ln.strip()]
    parsed = [json.loads(ln) for ln in lines]
    assert any(isinstance(x, dict) and x.get("type") == "KEY_MINTED" for x in parsed)
