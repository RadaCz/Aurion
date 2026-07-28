"""TRAIN validation safety net (VS1 closure Slice 6, written BEFORE the cleanup).

tick_runner carries two consecutive `if ctype == "TRAIN":` blocks: the first is
a guard-only duplicate (same rejects, same event-id offsets) that falls through
into the second, which re-validates and does the real work. These tests pin the
canonical behavior — every reject reason, cost deducted exactly once, exactly
one TRAIN_COMPLETE queued — so the duplicate block can be removed with proof
that nothing moved. All asserts read truth files (villages.json, events.jsonl).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick

pytestmark = [pytest.mark.product]


def _boot(tmp_path: Path) -> Path:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    (wd / "contract.json").write_text('{"schema":"contract_v0","world_seed":"1"}', encoding="utf-8")
    write_command(str(wd), player_id="p1", command_type="REGISTER",
                  payload={"nickname": "T", "village_name": "V", "x": 5, "y": 5},
                  client_request_id="reg")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    return wd


def _tick(wd: Path) -> None:
    run_tick(str(wd), contract_path=str(wd / "contract.json"))


def _village(wd: Path) -> tuple[str, dict]:
    doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    for vid, v in doc["villages"].items():
        if isinstance(v, dict) and v.get("owner_id") == "p1":
            return vid, v
    raise AssertionError("p1 village missing")


def _patch_village(wd: Path, **fields) -> None:
    doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    for _vid, v in doc["villages"].items():
        if isinstance(v, dict) and v.get("owner_id") == "p1":
            for key, val in fields.items():
                cur = v.get(key) if isinstance(v.get(key), dict) else {}
                cur.update(val)
                v[key] = cur
    (wd / "villages.json").write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")


def _train(wd: Path, unit: str, n: int, rid: str) -> None:
    vid, _v = _village(wd)
    write_command(str(wd), player_id="p1", command_type="TRAIN",
                  payload={"village_id": vid, "unit": unit, "count": n},
                  client_request_id=rid)


def _events(wd: Path) -> list[dict]:
    p = wd / "events.jsonl"
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _rejects(wd: Path, reason: str) -> list[dict]:
    return [e for e in _events(wd)
            if e.get("type") == "COMMAND_REJECTED" and (e.get("payload") or {}).get("reason") == reason]


def test_militia_train_accepted_and_event_queued_once(tmp_path: Path):
    wd = _boot(tmp_path)
    _train(wd, "militia", 3, "t_ok")
    _tick(wd)
    _vid, v = _village(wd)
    queue = v.get("train_queue") or []
    assert len(queue) == 1 and queue[0].get("unit") == "militia" and queue[0].get("amount") == 3
    completes = [e for e in _events(wd) if e.get("type") == "TRAIN_COMPLETE"
                 and (e.get("payload") or {}).get("unit") == "militia"]
    assert len(completes) == 1, f"exactly one TRAIN_COMPLETE, got {len(completes)}"


def test_scout_without_barracks_rejected(tmp_path: Path):
    wd = _boot(tmp_path)
    _train(wd, "scout", 1, "t_scout")
    _tick(wd)
    assert len(_rejects(wd, "barracks_required")) == 1
    _vid, v = _village(wd)
    assert not (v.get("train_queue") or []), "rejected train must not enqueue"


def test_food_deficit_rejected(tmp_path: Path):
    wd = _boot(tmp_path)
    _patch_village(wd, troops={"militia": 5}, resources={"food": 0})
    _train(wd, "militia", 1, "t_food")
    _tick(wd)
    assert len(_rejects(wd, "food_deficit")) == 1


def test_train_queue_full_rejected(tmp_path: Path):
    wd = _boot(tmp_path)
    for i in range(10):  # max_train_queue_len default 10
        _train(wd, "militia", 1, f"t_fill_{i}")
    _tick(wd)
    _train(wd, "militia", 1, "t_over")
    _tick(wd)
    assert len(_rejects(wd, "train_queue_full")) == 1
    _vid, v = _village(wd)
    assert len(v.get("train_queue") or []) == 10


def test_train_amount_cap_rejected(tmp_path: Path):
    wd = _boot(tmp_path)
    _train(wd, "militia", 101, "t_cap")  # max_train_per_command default 100
    _tick(wd)
    assert len(_rejects(wd, "train_amount_cap")) == 1


def test_scout_cost_deducted_exactly_once(tmp_path: Path):
    wd = _boot(tmp_path)
    # A6 rebase: scout cost is 4W 2C 1I 2F per unit; patched village needs
    # all four resources (was wood+food only under the pre-A6 30W/20F cost).
    _patch_village(wd, buildings={"barracks": 1},
                   resources={"wood": 200, "clay": 200, "iron": 200, "food": 200})
    # Control tick first: production adds resources every tick, so measure the
    # per-tick delta with NO command, then train and assert the exact cost gap.
    _vid, s0 = _village(wd)
    _tick(wd)
    _vid, s1 = _village(wd)
    prod = {k: int(s1["resources"][k]) - int(s0["resources"][k])
            for k in ("wood", "clay", "iron", "food")}
    _train(wd, "scout", 2, "t_cost")
    _tick(wd)
    _vid, s2 = _village(wd)
    from game.mvp.unit_economy import unit_train_cost
    cost = unit_train_cost("scout", amount=2)
    paid = {k: int(s1["resources"][k]) + prod[k] - int(s2["resources"][k])
            for k in ("wood", "clay", "iron", "food")}
    for k in ("wood", "clay", "iron", "food"):
        assert paid[k] == int(cost.get(k, 0)), f"{k} cost paid exactly once, got {paid} vs {cost}"
    queue = s2.get("train_queue") or []
    assert len(queue) == 1 and queue[0].get("unit") == "scout" and queue[0].get("amount") == 2
    completes = [e for e in _events(wd) if e.get("type") == "TRAIN_COMPLETE"
                 and (e.get("payload") or {}).get("unit") == "scout"]
    assert len(completes) == 1
