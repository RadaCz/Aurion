"""C8.1 unit tests for game/mvp/threat_retaliation_v1 defense-decision logic (pure, no pipeline).

Covers: early/late cancel, R1 (cancel does NOT touch threat), R2 event-log reconstruction, the
stale/lost mirror invariants of load_pending, and the SSOT defense projection shape/economy. The
full command/event pipeline behaviours (real PATROL idempotence, cancelled resolve no-op, wall/train
combat effect) live in tests/test_defense_decision_c8_1_integration_v1.py.
"""
from __future__ import annotations

import json
from pathlib import Path

from game.mvp import threat_retaliation_v1 as tr


def _world():
    return {"tick": 0, "threat": {"by_player": {}}, "params": {}}


def _villages(x=5, y=5, troops=None, wall=0, resources=None):
    return {"villages": {"v1": {"owner_id": "p1", "x": x, "y": y,
                                "troops": dict(troops or {}),
                                "buildings": {"wall": {"level": int(wall)}},
                                "resources": dict(resources or {"wood": 999, "clay": 999, "iron": 999, "food": 999})}}}


def _schedule(w, *, tick=0, threat=100):
    tr._threat(w)["p1"] = int(threat)
    prog = {"village_x": 5, "village_y": 5, "village_id": "v1", "owned_tiles": 0, "hq_level": 1}
    plan = tr.compute_retaliation_plan(w, player_id="p1", tick=tick, progress=prog)
    assert plan is not None
    tr.schedule_retaliation(w, plan)
    return plan


# ---- early / late cancel ----
def test_early_patrol_cancels_the_strike():
    w = _world()
    plan = _schedule(w, tick=0)
    assert tr.can_cancel_retaliation(w, "p1", tick=0) is True
    res = tr.cancel_retaliation(w, player_id="p1", tick=0, by="patrol")
    assert res["cancelled"] is True and res["retaliation_id"] == plan["id"]
    assert res["record"]["type"] == "RETALIATION_CANCELLED"
    assert tr.is_cancelled(w, plan["id"]) is True
    assert "p1" not in w["retaliation"]["pending"]
    assert tr.retaliation_projection(w, "p1", tick=1) is None


def test_late_patrol_cannot_cancel():
    w = _world()
    plan = _schedule(w, tick=0)
    deadline = int(plan["created_tick"]) + int(plan["warning_ticks"])
    assert tr.can_cancel_retaliation(w, "p1", tick=deadline) is False
    res = tr.cancel_retaliation(w, player_id="p1", tick=deadline, by="patrol")
    assert res["cancelled"] is False and res["reason_key"] == "defense.cancel.too_late"
    assert tr.is_cancelled(w, plan["id"]) is False
    assert "p1" in w["retaliation"]["pending"]


# ---- R1: cancelling never touches threat (the PATROL's own -threat is the only reduction) ----
def test_cancel_does_not_change_threat():
    w = _world()
    _schedule(w, tick=0, threat=60)
    before = tr.player_threat(w, "p1")
    r1 = tr.cancel_retaliation(w, player_id="p1", tick=0)
    assert r1["cancelled"] is True
    assert tr.player_threat(w, "p1") == before          # NOT relieved by the cancel
    r2 = tr.cancel_retaliation(w, player_id="p1", tick=0)
    assert r2["cancelled"] is False and r2["reason_key"] == "defense.cancel.none_pending"
    assert tr.player_threat(w, "p1") == before          # still unchanged (idempotent)


# ---- R2: pure reconstruction from the event log ----
def _resolve_ev(rid, *, execute_tick, created_tick=0, warn=8, pid="p1"):
    return {"type": "RETALIATION_RESOLVE", "id": rid, "execute_tick": execute_tick,
            "created_tick": created_tick,
            "payload": {"defender_id": pid, "warning_ticks": warn, "troops": {"militia": 3},
                        "from_x": 0, "from_y": 0, "to_x": 5, "to_y": 5}}


def _cancel_ev(cid, rid, *, pid="p1", tick=1):
    return {"type": "RETALIATION_CANCELLED", "id": cid,
            "payload": {"cancellation_id": cid, "retaliation_id": rid, "player_id": pid, "cancelled_tick": tick}}


def test_reconstruct_pending_cancelled_resolved():
    events = [_resolve_ev("r1", execute_tick=14), _resolve_ev("r2", execute_tick=3),
              _cancel_ev("c1", "r1", tick=2)]
    recon = tr.reconstruct_retaliation_state(events, tick=5)
    assert recon["cancelled_ids"] == ["r1"]
    assert "p1" not in recon["pending"]                 # r1 cancelled -> not pending
    assert recon["resolved_ids"] == ["r2"]              # r2 came due (execute 3 <= 5), not cancelled


# ---- load_pending invariants: stale mirror can't fake a cancel; lost mirror recovers ----
def _write_events(wd: Path, events):
    wd.mkdir(parents=True, exist_ok=True)
    (wd / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")


def test_stale_cancel_mirror_cannot_kill_a_live_strike(tmp_path):
    wd = tmp_path
    _write_events(wd, [_resolve_ev("r1", execute_tick=14)])       # a live strike, never cancelled
    w = _world()
    # a stale/bogus mirror claims r1 is cancelled — but there is NO cancel event
    w["retaliation"] = {"pending": {}, "cancelled_retaliation_events": ["r1"], "resolved_retaliation_events": []}
    auth = tr.load_pending(str(wd), w, tick=5, reconcile=True)
    assert "p1" in auth                                            # strike survives (event-log wins)
    assert w["retaliation"]["cancelled_retaliation_events"] == []  # stale mirror scrubbed


def test_lost_cancel_mirror_recovers_from_events(tmp_path):
    wd = tmp_path
    _write_events(wd, [_resolve_ev("r1", execute_tick=14), _cancel_ev("c1", "r1", tick=2)])
    w = _world()
    w["retaliation"] = {"pending": {"p1": {"retaliation_id": "r1"}},  # stale pending
                        "cancelled_retaliation_events": [], "resolved_retaliation_events": []}
    auth = tr.load_pending(str(wd), w, tick=5, reconcile=True)
    assert "p1" not in auth                                        # cancel recovered from events
    assert w["retaliation"]["cancelled_retaliation_events"] == ["r1"]


# ---- R5: projection is priced/timed from the real economy ----
def test_defense_projection_uses_real_economy():
    w = _world()
    _schedule(w, tick=0)                                           # arrive = 0 + 8 + 6 = 14
    proj = tr.defense_projection(w, _villages(wall=0, troops={"militia": 2}), "p1", tick=0)
    assert proj["schema"] == "defense_decision_v2"
    assert proj["arrive_tick"] == 14 and proj["eta_ticks"] == 14
    assert proj["current_defense"]["defense_power"] == 2          # 2 militia (def 1) + wall 0
    # wall option carries a real cost dict + a completion tick, not a hand constant
    assert proj["wall"]["cost"] and "wood" in proj["wall"]["cost"]
    assert proj["wall"]["defense_delta"] == 2                     # one wall level = +2 (battle SSOT)
    assert isinstance(proj["wall"]["completion_tick"], int)
    assert proj["wall"]["completes_before_attack"] is True        # plenty of time at tick 0
    assert proj["wall"]["action"] == "VILLAGE_BUILD_START"
    # training is a real +5 batch (one job), cost from unit_economy, not a per-unit-as-job fiction
    assert proj["training"]["action"] == "TRAIN" and proj["training"]["amount"] == 5
    assert isinstance(proj["training"]["cost"], dict)
    assert proj["recommended_action"] == "patrol"                 # still cancellable + affordable at tick 0
    # patrol option is fully described + available
    assert proj["patrol"]["available"] is True and proj["patrol"]["can_afford"] is True
    assert proj["patrol"]["resulting_threat"] == max(0, proj["current_threat"] - 15)

    late = tr.defense_projection(w, _villages(), "p1", tick=13)   # eta 1 -> wall cannot finish
    assert late["wall"]["completes_before_attack"] is False
    assert late["can_cancel"] is False


# ---- point 2: patrol is only recommended when it is actually executable ----
def test_patrol_not_recommended_without_food():
    w = _world()
    _schedule(w, tick=0)
    proj = tr.defense_projection(w, _villages(wall=0, troops={}, resources={"food": 3}), "p1", tick=0)
    assert proj["patrol"]["can_cancel"] is True                   # still in the warning window
    assert proj["patrol"]["can_afford"] is False                  # but no food for the patrol
    assert proj["patrol"]["available"] is False
    assert proj["recommended_action"] != "patrol"                 # falls through to fortify/train/brace


# ---- point 3: the training batch matches the real preview + a real TRAIN of the same amount ----
def test_training_batch_parity_with_preview():
    from game.mvp.action_preview_v1 import preview_train
    w = _world()
    _schedule(w, tick=0)
    proj = tr.defense_projection(w, _villages(), "p1", tick=0)
    p5 = preview_train({}, unit="militia", amount=5)
    p1 = preview_train({}, unit="militia", amount=1)
    assert proj["training"]["amount"] == 5
    assert proj["training"]["cost"] == p5["cost"]                 # cost scales with the batch amount
    assert proj["training"]["duration_ticks"] == int(p5["duration_ticks"])
    # duration is amount-independent in this economy (batch base, not per-unit summed)
    assert int(p5["duration_ticks"]) == int(p1["duration_ticks"])


# ---- point 4: queue projection reflects an active job + a queued job (not queue_free) ----
def test_queue_projection_reflects_active_and_queued():
    w = _world()
    _schedule(w, tick=0)
    vs = _villages()
    v = vs["villages"]["v1"]
    v["build_active"] = {"active": True, "finish_tick": 5, "building": "farm"}
    v["build_queue"] = [{"finish_tick": 9, "building": "warehouse"}]
    proj = tr.defense_projection(w, vs, "p1", tick=0)
    wall = proj["wall"]
    assert wall["active_finish_tick"] == 5 and wall["queued_jobs"] == 1
    assert wall["queue_free"] is False                            # busy queue is NOT free
    assert wall["can_enqueue"] is True                            # but a new job can still be enqueued
    assert wall["earliest_start_tick"] == 9                       # after active(5) + queued(9)
    assert wall["completion_tick"] == 9 + wall["duration_ticks"]  # new job waits behind the queue
