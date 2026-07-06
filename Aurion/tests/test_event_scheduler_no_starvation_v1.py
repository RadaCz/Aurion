"""Regression: a far-future event must NOT starve a due event behind it in the append-only log.

The event log is in EMISSION order, not execute_tick order. A long-scheduled event (e.g. a siege
or season event for tick 50) emitted before a TRAIN_COMPLETE (tick 3) sits earlier in the file. The
old loop did `break` on the first future event, so the due TRAIN_COMPLETE was never applied until
tick 50 — which is why trained troops never appeared in the multi-guest live world.

With the fix, due events are applied at their tick regardless of a far-future event before them, and
each event is still applied exactly once. (In-order logs are byte-identical — golden-safe.)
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


def test_far_future_event_does_not_starve_due_train_complete(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=100)

    _append_jsonl(wd / "commands.jsonl", {"schema": "command_v0", "id": "c0", "tick": 0,
                                          "type": "FOUND_VILLAGE", "player_id": "p1", "payload": {"name": "P1"}})
    run(str(wd), contract_path=_contract(), ticks=1)  # tick 0 -> village exists
    villages = _read(wd / "villages.json")["villages"]
    v1 = next(vid for vid, v in villages.items() if isinstance(v, dict) and v.get("owner_id") == "p1")

    # Inject a FAR-FUTURE no-op event BEFORE the train completion will be appended to the log.
    _append_jsonl(wd / "events.jsonl", {"schema": "event_v0", "id": "far_future_blocker",
                                        "execute_tick": 50, "type": "RESOURCE_TICK", "payload": {}})

    # tick 1: train 5 militia. TRAIN_COMPLETE (~tick 3) is appended AFTER the blocker.
    _append_jsonl(wd / "commands.jsonl", {"schema": "command_v0", "id": "c1", "tick": 1,
                                          "type": "TRAIN", "player_id": "p1",
                                          "payload": {"village_id": v1, "unit": "militia", "amount": 5}})
    run(str(wd), contract_path=_contract(), ticks=6)  # ticks 1..6, well past the train completion

    villages = _read(wd / "villages.json")["villages"]
    militia = int(villages[v1]["troops"].get("militia", 0) or 0)
    assert militia >= 5, (
        f"due TRAIN_COMPLETE was starved behind the far-future event (militia={militia}, expected >=5)"
    )
