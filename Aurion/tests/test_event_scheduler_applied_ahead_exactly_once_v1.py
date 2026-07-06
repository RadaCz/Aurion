"""Regression (the OTHER half of the scheduler fix): an event applied behind a future-event gap
must be applied EXACTLY ONCE — it must NOT be re-applied when the far-future event finally comes
due and the cursor sweeps over it.

Guards the cursors.applied_events_ahead bookkeeping in game/mvp/tick_runner.py.
"""

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run


def _append_jsonl(p: Path, obj: dict):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, sort_keys=True) + "\n")


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def test_due_event_behind_gap_applies_exactly_once(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=200)

    _append_jsonl(wd / "commands.jsonl", {"schema": "command_v0", "id": "c0", "tick": 0,
                                          "type": "FOUND_VILLAGE", "player_id": "p1", "payload": {"name": "P1"}})
    run(str(wd), contract_path=_contract(), ticks=1)
    villages = _read(wd / "villages.json")["villages"]
    v1 = next(vid for vid, v in villages.items() if isinstance(v, dict) and v.get("owner_id") == "p1")

    # far-future blocker BEFORE the train completion in the log
    _append_jsonl(wd / "events.jsonl", {"schema": "event_v0", "id": "far_future_blocker",
                                        "execute_tick": 50, "type": "RESOURCE_TICK", "payload": {}})
    _append_jsonl(wd / "commands.jsonl", {"schema": "command_v0", "id": "c1", "tick": 1,
                                          "type": "TRAIN", "player_id": "p1",
                                          "payload": {"village_id": v1, "unit": "militia", "amount": 5}})

    # Run to tick 6: TRAIN_COMPLETE applied behind the gap; militia credited; recorded as applied-ahead.
    run(str(wd), contract_path=_contract(), ticks=6)
    world = _read(wd / "world.json")
    villages = _read(wd / "villages.json")["villages"]
    mil_6 = int(villages[v1]["troops"].get("militia", 0) or 0)
    assert mil_6 >= 5, f"militia should be credited behind the gap, got {mil_6}"
    ahead = world.get("cursors", {}).get("applied_events_ahead") or []
    assert ahead, "the applied-behind-gap event must be tracked in cursors.applied_events_ahead"

    # Run past tick 50: the far-future event comes due; the cursor sweeps over the already-applied
    # TRAIN_COMPLETE — it must NOT be applied again.
    run(str(wd), contract_path=_contract(), ticks=46)  # ticks 7..52
    world2 = _read(wd / "world.json")
    villages2 = _read(wd / "villages.json")["villages"]
    mil_52 = int(villages2[v1]["troops"].get("militia", 0) or 0)
    assert mil_52 == mil_6, f"TRAIN_COMPLETE re-applied (exactly-once broken): {mil_6} -> {mil_52}"
    ahead2 = world2.get("cursors", {}).get("applied_events_ahead") or []
    assert not ahead2, f"applied_events_ahead must clear once the gap resolves, got {ahead2}"
