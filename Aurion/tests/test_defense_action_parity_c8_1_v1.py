"""C8.1 #3/#4 — action parity: the defense projection must never advertise an ENABLED action the
production command would then reject, and a DISABLED action must be rejected by the command for the
SAME reason. Both sides of the contract are checked against the real TRAIN / VILLAGE_BUILD_START /
PATROL commands (write_command + run_tick).
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import run_tick
from game.mvp.threat_retaliation_v1 import defense_projection, load_pending


@pytest.fixture
def wd():
    with tempfile.TemporaryDirectory() as td:
        yield Path(td)


def _read(wd: Path, name: str):
    p = wd / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _write(wd: Path, name: str, obj) -> None:
    (wd / name).write_text(json.dumps(obj), encoding="utf-8")


def _events(wd: Path, etype: str):
    p = wd / "events.jsonl"
    if not p.exists():
        return []
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines()
            if ln.strip() and json.loads(ln).get("type") == etype]


def _boot(wd: Path, *, threat: int = 100):
    _write(wd, "world.json",
           {"schema": "world_v0", "seed": "c81_parity", "tick": 0, "season": {"season_id": "S1", "end_tick": 9999}})
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    run_tick(str(wd), "")
    w = _read(wd, "world.json")
    w.setdefault("threat", {}).setdefault("by_player", {})["p1"] = int(threat)
    _write(wd, "world.json", w)
    run_tick(str(wd), "")
    vid = sorted(_read(wd, "villages.json")["villages"].keys())[0]
    return vid


def _proj(wd: Path):
    world = _read(wd, "world.json")
    villages = _read(wd, "villages.json")
    load_pending(str(wd), world, int(world.get("tick") or 0), reconcile=True)
    return defense_projection(world, villages, "p1", int(world.get("tick") or 0))


def _reject_reason(wd: Path, ctype: str):
    """The reason of the most recent COMMAND_REJECTED for this command type, or None if accepted."""
    rej = [e for e in _events(wd, "COMMAND_REJECTED")
           if str((e.get("payload") or {}).get("command_type") or "") == ctype]
    return str(rej[-1]["payload"].get("reason")) if rej else None


def _run_command(wd: Path, ctype: str, payload: dict, req: str):
    write_command(str(wd), "p1", ctype, payload, req)
    run_tick(str(wd), "")


# ================================ PATROL ================================
def test_patrol_enabled_accepted(wd):
    vid = _boot(wd)
    proj = _proj(wd)
    assert proj["patrol"]["enabled"] is True and proj["patrol"]["disabled_reason_key"] is None
    _run_command(wd, "PATROL", {"village_id": vid}, "p1")
    assert _reject_reason(wd, "PATROL") is None                 # command accepted


def test_patrol_disabled_no_food_rejected_same_reason(wd):
    vid = _boot(wd)
    vs = _read(wd, "villages.json")
    vs["villages"][vid]["resources"]["food"] = 3                # below the 10-food patrol cost
    _write(wd, "villages.json", vs)
    proj = _proj(wd)
    assert proj["patrol"]["enabled"] is False
    assert proj["patrol"]["disabled_reason_key"] == "defense.disabled.patrol_not_enough_food"
    _run_command(wd, "PATROL", {"village_id": vid}, "p1")
    assert _reject_reason(wd, "PATROL") == "patrol_not_enough_food"


# ================================ BUILD WALL ================================
def test_wall_enabled_accepted(wd):
    vid = _boot(wd)
    proj = _proj(wd)
    assert proj["wall"]["enabled"] is True and proj["wall"]["disabled_reason_key"] is None
    _run_command(wd, "VILLAGE_BUILD_START", {"village_id": vid, "building": "wall"}, "b1")
    assert _reject_reason(wd, "VILLAGE_BUILD_START") is None
    assert isinstance(_read(wd, "villages.json")["villages"][vid].get("build_active"), dict)


def test_wall_disabled_insufficient_resources_rejected_same_reason(wd):
    vid = _boot(wd)
    vs = _read(wd, "villages.json")
    vs["villages"][vid]["resources"] = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    _write(wd, "villages.json", vs)
    proj = _proj(wd)
    assert proj["wall"]["enabled"] is False
    assert proj["wall"]["disabled_reason_key"] == "defense.disabled.insufficient_resources"
    _run_command(wd, "VILLAGE_BUILD_START", {"village_id": vid, "building": "wall"}, "b1")
    assert _reject_reason(wd, "VILLAGE_BUILD_START") == "insufficient_resources"


# ================================ TRAIN result parity (C8.1.1) ================================
def _militia_cost_patch(monkeypatch, *, wood_per_unit: int = 10):
    """Militia is free in unit_economy; patch cost so batch-affordance is testable."""
    from game.mvp import unit_economy
    from game.mvp import action_preview_v1
    orig = unit_economy.unit_train_cost

    def cost(unit, *, amount=1):
        if str(unit) == "militia":
            n = max(1, int(amount))
            return {"wood": int(wood_per_unit) * n, "clay": 0, "iron": 0, "food": 0}
        return orig(unit, amount=amount)

    monkeypatch.setattr(unit_economy, "unit_train_cost", cost)
    monkeypatch.setattr(action_preview_v1, "unit_train_cost", cost)
    from game.mvp import tick_runner
    monkeypatch.setattr(tick_runner, "unit_train_cost", cost)


def _ruleset_queue_len_patch(monkeypatch, max_len: int):
    from game.mvp import rulesets
    from game.mvp import tick_runner
    orig = rulesets.get_ruleset

    def patched(world):
        rs = orig(world)
        params = dict(rs.get("params") or {})
        params["max_train_queue_len"] = int(max_len)
        return {**rs, "params": params}

    monkeypatch.setattr(rulesets, "get_ruleset", patched)
    monkeypatch.setattr(tick_runner, "get_ruleset", patched)


def _militia_count(wd: Path, vid: str) -> int:
    return int(_read(wd, "villages.json")["villages"][vid].get("troops", {}).get("militia", 0) or 0)


def _advance_to_train_complete(wd: Path) -> None:
    while True:
        vs = _read(wd, "villages.json")
        pending = False
        for vv in vs.get("villages", {}).values():
            if isinstance(vv.get("train_queue"), list) and vv["train_queue"]:
                pending = True
                break
        if not pending:
            break
        run_tick(str(wd), "")


def test_train_batch_result_parity_exactly_one_batch(monkeypatch, wd):
    """Projection +5 militia matches real TRAIN completion and defense delta."""
    from game.mvp import defense_rules_v1 as dr
    _militia_cost_patch(monkeypatch, wood_per_unit=10)
    vid = _boot(wd)
    vs = _read(wd, "villages.json")
    vs["villages"][vid]["resources"] = {"wood": 50, "clay": 0, "iron": 0, "food": 100}
    _write(wd, "villages.json", vs)
    before = _militia_count(wd, vid)
    proj = _proj(wd)
    tr = proj["training"]
    assert tr["amount"] == 5
    assert tr["enabled"] is True and tr["affordable_amount"] == 5
    assert tr["completes_before_attack"] is True
    assert tr["effect"]["militia_added"] == 5
    assert tr["defense_delta"] == 5 * dr.unit_defense("militia")
    _run_command(wd, "TRAIN", {"village_id": vid, "unit": "militia", "count": 5}, "t1")
    assert _reject_reason(wd, "TRAIN") is None
    _advance_to_train_complete(wd)
    added = _militia_count(wd, vid) - before
    assert added == 5
    assert added * dr.unit_defense("militia") == tr["defense_delta"]


def test_train_batch_result_parity_below_one_batch(monkeypatch, wd):
    _militia_cost_patch(monkeypatch, wood_per_unit=10)
    vid = _boot(wd)
    vs = _read(wd, "villages.json")
    vs["villages"][vid]["resources"] = {"wood": 40, "clay": 0, "iron": 0, "food": 100}
    _write(wd, "villages.json", vs)
    proj = _proj(wd)
    tr = proj["training"]
    assert tr["enabled"] is False
    assert tr["affordable_amount"] == 0
    assert tr["effect"]["militia_added"] == 0
    assert tr["defense_delta"] == 0
    assert tr["disabled_reason_key"] == "defense.disabled.insufficient_resources"
    _run_command(wd, "TRAIN", {"village_id": vid, "unit": "militia", "count": 5}, "t1")
    assert _reject_reason(wd, "TRAIN") == "insufficient_resources"


def test_train_queue_custom_max_len_2(monkeypatch, wd):
    _ruleset_queue_len_patch(monkeypatch, 2)
    vid = _boot(wd)
    vs = _read(wd, "villages.json")
    vs["villages"][vid]["train_queue"] = [
        {"event_id": "tq_0", "unit": "militia", "amount": 1, "complete_tick": 999}]
    _write(wd, "villages.json", vs)
    proj = _proj(wd)
    assert proj["training"]["enabled"] is True
    _run_command(wd, "TRAIN", {"village_id": vid, "unit": "militia", "count": 5}, "t1a")
    assert _reject_reason(wd, "TRAIN") is None
    vs = _read(wd, "villages.json")
    assert len(vs["villages"][vid]["train_queue"]) == 2
    proj2 = _proj(wd)
    assert proj2["training"]["enabled"] is False
    assert proj2["training"]["disabled_reason_key"] == "defense.disabled.train_queue_full"
    _run_command(wd, "TRAIN", {"village_id": vid, "unit": "militia", "count": 5}, "t1b")
    assert _reject_reason(wd, "TRAIN") == "train_queue_full"


# ================================ TRAIN ================================
def test_train_militia_enabled_accepted(wd):
    vid = _boot(wd)
    proj = _proj(wd)
    assert proj["training"]["enabled"] is True and proj["training"]["disabled_reason_key"] is None
    _run_command(wd, "TRAIN", {"village_id": vid, "unit": "militia", "count": proj["training"]["amount"]}, "t1")
    assert _reject_reason(wd, "TRAIN") is None
    assert _read(wd, "villages.json")["villages"][vid]["train_queue"], "job enqueued"


def test_train_full_queue_disabled_rejected_same_reason(wd):
    vid = _boot(wd)
    vs = _read(wd, "villages.json")
    vs["villages"][vid]["train_queue"] = [
        {"event_id": f"tq_{i}", "unit": "militia", "amount": 1, "complete_tick": 999} for i in range(10)]
    _write(wd, "villages.json", vs)
    proj = _proj(wd)
    assert proj["training"]["enabled"] is False
    assert proj["training"]["disabled_reason_key"] == "defense.disabled.train_queue_full"
    _run_command(wd, "TRAIN", {"village_id": vid, "unit": "militia", "count": 5}, "t1")
    assert _reject_reason(wd, "TRAIN") == "train_queue_full"


def test_train_barracks_gated_unit_parity(wd):
    # the projection recommends militia (no barracks), but the validator must agree with the command
    # for a barracks-gated unit too: archer without barracks is rejected for the SAME reason.
    from game.mvp import defense_rules_v1 as dr
    vid = _boot(wd)
    v = _read(wd, "villages.json")["villages"][vid]
    from game.mvp.action_preview_v1 import preview_train
    cost = preview_train(v, unit="archer", amount=5)["cost"]
    assert dr.train_disabled_reason(v, unit="archer", amount=5, cost=cost) == "barracks_required"
    _run_command(wd, "TRAIN", {"village_id": vid, "unit": "archer", "count": 5}, "ta")
    assert _reject_reason(wd, "TRAIN") == "barracks_required"


# ================================ no incoming warning ================================
def test_no_incoming_no_projection(wd):
    # registered player, NO strike scheduled -> the projection offers nothing
    _write(wd, "world.json",
           {"schema": "world_v0", "seed": "c81_none", "tick": 0, "season": {"season_id": "S1", "end_tick": 9999}})
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    run_tick(str(wd), "")
    assert _proj(wd) is None
