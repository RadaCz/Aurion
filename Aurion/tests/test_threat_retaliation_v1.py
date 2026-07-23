"""Focused C7.1 tests for game/mvp/threat_retaliation_v1 (pure, deterministic, no browser).

Battle CONSEQUENCES (losses/loot/report/replay/stats) are exercised end-to-end through the shared
_resolve_battle lifecycle by the conflict audit; here we test the scheduler + threat rules.
"""
from __future__ import annotations

import json

from pathlib import Path

import pytest

from game.mvp import threat_retaliation_v1 as tr

_CONTRACT = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"


def _world():
    return {"tick": 0, "threat": {"by_player": {}}, "params": {}}


def _prog(x=0, y=0, **kw):
    d = {"village_x": x, "village_y": y, "village_id": "v1"}
    d.update(kw)
    return d


# ---- threat rules ----
def test_raid_plus_claim_reaches_threshold_naturally():
    w = _world()
    # one raid now reaches the retaliation line on its own (the guided chain drives exactly one),
    # and a follow-up claim stacks on top of it.
    assert tr.record_aggression(w, player_id="p1", event_id="e_raid", kind="raid") == 60
    assert tr.record_aggression(w, player_id="p1", event_id="e_claim", kind="claim") == 25
    assert tr.player_threat(w, "p1") == 85
    assert tr.player_threat(w, "p1") >= tr.DEFAULTS["retaliation_threshold"]


def test_rejected_kind_delta_zero():
    w = _world()
    assert tr.record_aggression(w, player_id="p1", event_id="e", kind="rejected") == 0
    assert tr.player_threat(w, "p1") == 0


def test_duplicate_aggression_event_delta_zero():
    w = _world()
    assert tr.record_aggression(w, player_id="p1", event_id="same", kind="raid") == 60
    assert tr.record_aggression(w, player_id="p1", event_id="same", kind="raid") == 0
    assert tr.player_threat(w, "p1") == 60


def test_hook_never_fakes_success_on_bad_input():
    w = _world()
    assert tr.record_aggression(w, player_id="", event_id="e", kind="raid") == 0
    assert tr.record_aggression(w, player_id="p1", event_id="", kind="raid") == 0
    assert tr.player_threat(w, "p1") == 0


# ---- CHECKPOINT 0: per-player cap ----
def test_max_active_is_per_player_not_global():
    w = _world()
    tr._threat(w)["A"] = 100
    tr._threat(w)["B"] = 100
    pa = tr.compute_retaliation_plan(w, player_id="A", tick=0, progress=_prog())
    tr.schedule_retaliation(w, pa)
    pb = tr.compute_retaliation_plan(w, player_id="B", tick=0, progress=_prog(5, 5))
    assert pb is not None
    tr.schedule_retaliation(w, pb)
    assert len(tr.list_active_retaliations(w)) == 2
    assert tr.compute_retaliation_plan(w, player_id="A", tick=1, progress=_prog()) is None
    assert len(tr.list_active_retaliations(w, "A")) == 1


# ---- CHECKPOINT A: event queue is the scheduler ----
def test_schedule_emits_event_with_stable_schema():
    w = _world()
    tr._threat(w)["p1"] = 80
    plan = tr.compute_retaliation_plan(w, player_id="p1", tick=10, progress=_prog(2, 3))
    ev = tr.schedule_retaliation(w, plan)
    assert ev["type"] == "RETALIATION_RESOLVE"
    assert ev["id"] == plan["id"] == ev["retaliation_id"]
    assert ev["execute_tick"] == plan["arrive_tick"]
    assert ev["payload"]["defender_id"] == "p1" and ev["payload"]["to_x"] == 2


def test_warning_ticks_are_part_of_timing():
    w = _world()
    tr._threat(w)["p1"] = 80
    plan = tr.compute_retaliation_plan(w, player_id="p1", tick=10, progress=_prog())
    assert plan["arrive_tick"] == 10 + tr.DEFAULTS["warning_ticks"] + tr.DEFAULTS["travel_ticks"]
    assert plan["warning_until_tick"] == 10 + tr.DEFAULTS["warning_ticks"]


def test_execute_tick_is_created_plus_warning_plus_travel():
    w = _world()
    tr._threat(w)["p1"] = 80
    plan = tr.compute_retaliation_plan(w, player_id="p1", tick=5, progress=_prog())
    ev = tr.schedule_retaliation(w, plan)
    assert ev["execute_tick"] == 5 + tr.DEFAULTS["warning_ticks"] + tr.DEFAULTS["travel_ticks"]


def test_pending_reconstructable_from_event_queue():
    w = _world()
    tr._threat(w)["p1"] = 80
    plan = tr.compute_retaliation_plan(w, player_id="p1", tick=10, progress=_prog(2, 3))
    ev = tr.schedule_retaliation(w, plan)
    rebuilt = tr.pending_from_events([ev], tick=12, resolved_ids=[])
    assert rebuilt["p1"]["retaliation_id"] == plan["id"]
    assert rebuilt["p1"]["arrive_tick"] == plan["arrive_tick"]


def test_reload_keeps_pending_and_event():
    w = _world()
    tr._threat(w)["p1"] = 80
    plan = tr.compute_retaliation_plan(w, player_id="p1", tick=10, progress=_prog())
    ev = tr.schedule_retaliation(w, plan)
    w2 = json.loads(json.dumps(w))                 # persist/reload world
    ev2 = json.loads(json.dumps(ev))               # persist/reload event
    assert len(tr.list_active_retaliations(w2, "p1")) == 1
    assert tr.list_active_retaliations(w2, "p1")[0]["retaliation_id"] == ev2["id"]


# ---- projection (CHECKPOINT A/F) ----
def test_projection_phase_inbound_and_eta():
    w = _world()
    tr._threat(w)["p1"] = 80
    plan = tr.compute_retaliation_plan(w, player_id="p1", tick=10, progress=_prog(2, 3))
    tr.schedule_retaliation(w, plan)
    proj = tr.retaliation_projection(w, "p1", tick=12)
    assert proj["phase"] == "inbound" and proj["direction"] == "inbound" and proj["hostile"] is True
    assert proj["retaliation_id"] == plan["id"]
    assert proj["execute_tick"] == plan["arrive_tick"]
    assert proj["eta_ticks"] == plan["arrive_tick"] - 12


# ---- resolution bookkeeping (CHECKPOINT B post-hook) ----
def test_on_resolved_clears_pending_sets_cooldown_relieves_threat_once():
    w = _world()
    tr._threat(w)["p1"] = 80
    plan = tr.compute_retaliation_plan(w, player_id="p1", tick=0, progress=_prog())
    ev = tr.schedule_retaliation(w, plan)
    tr.on_retaliation_resolved(w, ev, tick=plan["arrive_tick"])
    assert tr.list_active_retaliations(w, "p1") == []                      # pending cleared
    assert tr.player_threat(w, "p1") == 80 - tr.DEFAULTS["threat_relief_on_resolve"]
    cd = w["retaliation"]["cooldown_until"]["p1"]
    assert cd == plan["arrive_tick"] + tr.DEFAULTS["cooldown_ticks"]
    # idempotent: a second call does not relieve threat again
    threat_after = tr.player_threat(w, "p1")
    tr.on_retaliation_resolved(w, ev, tick=plan["arrive_tick"])
    assert tr.player_threat(w, "p1") == threat_after


def test_cooldown_blocks_immediate_next():
    w = _world()
    tr._threat(w)["p1"] = 200
    plan = tr.compute_retaliation_plan(w, player_id="p1", tick=0, progress=_prog())
    ev = tr.schedule_retaliation(w, plan)
    tr.on_retaliation_resolved(w, ev, tick=plan["arrive_tick"])
    tr._threat(w)["p1"] = 200
    assert tr.compute_retaliation_plan(w, player_id="p1", tick=plan["arrive_tick"] + 1, progress=_prog()) is None
    later = plan["arrive_tick"] + tr.DEFAULTS["cooldown_ticks"] + 1
    assert tr.compute_retaliation_plan(w, player_id="p1", tick=later, progress=_prog()) is not None


# ---- tick_step (scheduler decision only) ----
def test_tick_step_emits_event_for_over_threshold_player():
    w = _world()
    tr._threat(w)["p1"] = 70
    villages = {"villages": {"v1": {"owner_id": "p1", "x": 0, "y": 0, "buildings": {"hq": {"level": 1}},
                                    "troops": {"militia": 3}, "resources": {"wood": 100}}}}
    out = tr.tick_step(w, {}, villages, tick=3, owners={})
    assert len(out["events"]) == 1 and out["events"][0]["type"] == "RETALIATION_RESOLVE"
    # second call while pending -> no new event (single active per player)
    out2 = tr.tick_step(w, {}, villages, tick=4, owners={})
    assert out2["events"] == []


def test_tick_step_noop_on_pristine_world():
    w = {"tick": 0}                                   # no threat, no retaliation
    out = tr.tick_step(w, {}, {"villages": {}}, tick=1, owners={})
    assert out == {"events": [], "scheduled": []}
    assert "threat" not in w and "retaliation" not in w   # never materialized (golden-safe)


def test_deterministic_same_state_same_event():
    def run():
        w = _world()
        tr.record_aggression(w, player_id="p1", event_id="r", kind="raid")
        tr.record_aggression(w, player_id="p1", event_id="c", kind="claim")
        plan = tr.compute_retaliation_plan(w, player_id="p1", tick=7, progress=_prog(1, 1, owned_tiles=2, hq_level=2))
        return tr.schedule_retaliation(w, plan)
    assert run() == run()


# ---- C7.2: event queue is the authority; mirror is only a validated cache ----
def test_missing_mirror_reconstructed_from_queue(tmp_path):
    w = _world()
    tr._threat(w)["p1"] = 80
    plan = tr.compute_retaliation_plan(w, player_id="p1", tick=10, progress=_prog(2, 3))
    ev = tr.schedule_retaliation(w, plan)
    (tmp_path / "events.jsonl").write_text(json.dumps(ev) + "\n", encoding="utf-8")
    w["retaliation"]["pending"] = {}                      # simulate lost mirror / restart
    auth = tr.load_pending(tmp_path, w, tick=12)
    assert auth.get("p1", {}).get("retaliation_id") == plan["id"]
    assert w["retaliation"]["pending"].get("p1")          # mirror rebuilt from queue
    proj = tr.retaliation_projection(w, "p1", 12)
    assert proj and proj["retaliation_id"] == plan["id"]  # travels still show it
    villages = {"villages": {"v1": {"owner_id": "p1", "x": 2, "y": 3, "buildings": {"hq": {"level": 1}},
                                    "troops": {"militia": 3}, "resources": {}}}}
    out = tr.tick_step(w, {}, villages, tick=12, owners={}, workdir=str(tmp_path))
    assert out["events"] == []                            # no second retaliation for p1


def test_stale_mirror_rejected(tmp_path):
    w = _world()
    tr._state(w)["pending"] = {"p1": {"retaliation_id": "ghost", "arrive_tick": 50, "created_tick": 0,
                                      "from_x": 0, "from_y": 0, "to_x": 0, "to_y": 0, "troops": {}, "defender_id": "p1"}}
    (tmp_path / "events.jsonl").write_text("", encoding="utf-8")   # no event in queue
    auth = tr.load_pending(tmp_path, w, tick=10)
    assert auth == {}                                     # queue has none -> not scheduled
    assert w["retaliation"]["pending"] == {}             # stale mirror dropped
    assert tr.retaliation_projection(w, "p1", 10) is None  # no phantom incoming


def test_per_player_cap_enforced_from_queue_after_mirror_loss(tmp_path):
    w = _world()
    tr._threat(w)["A"] = 100
    tr._threat(w)["B"] = 100
    pa = tr.compute_retaliation_plan(w, player_id="A", tick=0, progress=_prog(0, 0, village_id="va"))
    ea = tr.schedule_retaliation(w, pa)
    (tmp_path / "events.jsonl").write_text(json.dumps(ea) + "\n", encoding="utf-8")
    w["retaliation"]["pending"] = {}                     # lose mirror; A's cap must hold from queue
    villages = {"villages": {"va": {"owner_id": "A", "x": 0, "y": 0, "buildings": {"hq": {"level": 1}}, "troops": {}, "resources": {}},
                             "vb": {"owner_id": "B", "x": 5, "y": 5, "buildings": {"hq": {"level": 1}}, "troops": {}, "resources": {}}}}
    out = tr.tick_step(w, {}, villages, tick=1, owners={}, workdir=str(tmp_path))
    ids = [str((e.get("payload") or {}).get("defender_id")) for e in out["events"]]
    assert "A" not in ids and "B" in ids                 # A capped from queue; B gets its own


def test_event_schema_execute_tick_consistent_and_typed():
    w = _world()
    tr._threat(w)["p1"] = 80
    plan = tr.compute_retaliation_plan(w, player_id="p1", tick=10, progress=_prog())
    ev = tr.schedule_retaliation(w, plan)
    p = ev["payload"]
    assert isinstance(p["warning_ticks"], int) and isinstance(p["travel_ticks"], int)
    assert ev["execute_tick"] == ev["created_tick"] + p["warning_ticks"] + p["travel_ticks"]
    assert int(ev.get("schema_version") or 0) == 1


# ---- C7.2 #4: scheduling failure must never be silent (durable evidence) ----
def test_scheduling_failure_is_not_silent(tmp_path, monkeypatch):
    from game.mvp import tick_runner
    tick_runner.init_workdir(str(tmp_path), seed=1, season_length_ticks=1000)

    def _boom(*a, **k):
        raise ValueError("injected scheduling fault")

    monkeypatch.setattr(tr, "tick_step", _boom)
    tick_runner.run_tick(str(tmp_path), str(_CONTRACT))   # must not raise, but must leave DURABLE evidence
    # durable, append-only evidence in the event log (last_error.json can be overwritten by other checks).
    ev_txt = (tmp_path / "events.jsonl").read_text(encoding="utf-8")
    assert "RETALIATION_SCHEDULE_ERROR" in ev_txt and "retaliation_schedule_failed" in ev_txt, \
        "no durable event evidence of the scheduling failure (silent skip)"


# ---- C7.2 #3: resolution bookkeeping is atomic — a bookkeeping fault must not double-apply ----
def test_bookkeeping_fault_retry_applies_exactly_once(tmp_path, monkeypatch):
    from game.mvp import tick_runner
    import json as _j
    tick_runner.init_workdir(str(tmp_path), seed=1, season_length_ticks=1000)
    # fixture: add a defender player village with troops (test setup, not the audit).
    vp = tmp_path / "villages.json"
    vd = _j.loads(vp.read_text(encoding="utf-8"))
    vd["villages"]["pv"] = {"owner_id": "p1", "x": 1, "y": 1, "buildings": {"hq": {"level": 1}},
                            "troops": {"militia": 5}, "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}}
    vp.write_text(_j.dumps(vd), encoding="utf-8")
    # a DUE retaliation event (execute_tick=0) targeting pv.
    plan = {"id": "retal_p1_0_1", "player_id": "p1", "defender_village_id": "pv", "created_tick": 0,
            "warning_ticks": 0, "travel_ticks": 0, "warning_until_tick": 0, "arrive_tick": 0,
            "from_x": 0, "from_y": 1, "to_x": 1, "to_y": 1, "attacker_id": "npc_raiders",
            "troops": {"militia": 3}, "strength": 3, "threat_at_schedule": 60, "source_aggression_event_ids": []}
    ev = tr.retaliation_event(plan)
    with (tmp_path / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(_j.dumps(ev) + "\n")

    calls = {"n": 0}
    real = tr.on_retaliation_resolved

    def _flaky(world, e, tick):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ValueError("injected bookkeeping fault")
        return real(world, e, tick)

    monkeypatch.setattr(tr, "on_retaliation_resolved", _flaky)

    # attempt 1: bookkeeping fault -> run_tick raises -> nothing persisted.
    with pytest.raises(Exception):
        tick_runner.run_tick(str(tmp_path), str(_CONTRACT))
    troops1 = _j.loads(vp.read_text(encoding="utf-8"))["villages"]["pv"]["troops"].get("militia")
    assert troops1 == 5, "failed attempt must not persist troop losses"

    # attempt 2: succeeds -> applied exactly once.
    tick_runner.run_tick(str(tmp_path), str(_CONTRACT))
    vd2 = _j.loads(vp.read_text(encoding="utf-8"))
    troops2 = vd2["villages"]["pv"]["troops"].get("militia")
    assert troops2 < 5, "second attempt must apply the battle once"
    w2 = _j.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    resolved = (w2.get("retaliation") or {}).get("resolved_retaliation_events") or []
    assert resolved.count("retal_p1_0_1") == 1, "resolved exactly once"
    reports = list((tmp_path / "reports").glob("battle_retal_p1_0_1.json"))
    replays = list((tmp_path / "replays").glob("battle_retal_p1_0_1.json"))
    assert len(reports) == 1 and len(replays) == 1, "report + replay exist exactly once (stable filename)"


def test_strength_scales_with_progress():
    w = _world(); tr._threat(w)["p1"] = 60
    weak = tr.compute_retaliation_plan(w, player_id="p1", tick=0, progress=_prog(owned_tiles=0, hq_level=1))
    w2 = _world(); tr._threat(w2)["p1"] = 200
    strong = tr.compute_retaliation_plan(w2, player_id="p1", tick=0, progress=_prog(owned_tiles=6, hq_level=3))
    assert strong["strength"] > weak["strength"]
