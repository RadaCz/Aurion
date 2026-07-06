"""C8.1 integration tests — driven through the REAL command/event pipeline (write_command + run_tick),
not the pure helpers. Proves the authority + economic-parity requirements:

  R1  a PATROL that cancels a strike reduces threat by exactly the PATROL amount (−15), never +40.
  R3  a cancelled RETALIATION_RESOLVE is a no-op at its due tick: no battle, no report.
  R2  the cancel survives a lost world mirror (recovered from events.jsonl) and a stale mirror cannot
      fake a cancel.
  R4  real client_request_id idempotence: same id → charged once; a different id → a new legit patrol.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import run_tick


@pytest.fixture
def wd():
    with tempfile.TemporaryDirectory() as td:
        yield Path(td)


def _read(wd: Path, name: str):
    p = wd / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _events(wd: Path, etype: str):
    p = wd / "events.jsonl"
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        e = json.loads(ln)
        if e.get("type") == etype:
            out.append(e)
    return out


def _threat(wd: Path, pid="p1") -> int:
    w = _read(wd, "world.json") or {}
    return int(((w.get("threat") or {}).get("by_player") or {}).get(pid) or 0)


def _set_village_food(wd: Path, food: int) -> None:
    vs = _read(wd, "villages.json")
    vid = sorted(vs["villages"].keys())[0]
    vs["villages"][vid].setdefault("resources", {})["food"] = int(food)
    (wd / "villages.json").write_text(json.dumps(vs), encoding="utf-8")


def _boot(wd: Path, *, threat: int, food: int = 100):
    """Register a village, raise threat above the threshold and let the tick loop SCHEDULE one strike.
    Returns (village_id, retaliation_event)."""
    (wd / "world.json").write_text(json.dumps(
        {"schema": "world_v0", "seed": "c81_int", "tick": 0, "season": {"season_id": "S1", "end_tick": 9999}}),
        encoding="utf-8")
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    run_tick(str(wd), "")
    _set_village_food(wd, food)
    w = _read(wd, "world.json")
    w.setdefault("threat", {}).setdefault("by_player", {})["p1"] = int(threat)
    (wd / "world.json").write_text(json.dumps(w), encoding="utf-8")
    run_tick(str(wd), "")  # tick loop schedules the retaliation
    retal = _events(wd, "RETALIATION_RESOLVE")
    assert len(retal) == 1, "expected exactly one scheduled strike"
    vid = sorted(_read(wd, "villages.json")["villages"].keys())[0]
    return vid, retal[0]


def _patrol(wd: Path, vid: str, req_id: str) -> None:
    write_command(str(wd), "p1", "PATROL", {"village_id": vid}, req_id)
    run_tick(str(wd), "")


# ---- R1: cancel reduces threat by the PATROL amount only (60 -> 45), everywhere ----
def test_patrol_cancel_threat_is_minus_15_not_minus_55(wd):
    vid, retal = _boot(wd, threat=60)
    assert _threat(wd) == 60
    _patrol(wd, vid, "pat1")  # tick 2, within warning window (deadline = created+8)
    # world state
    assert _threat(wd) == 45, "PATROL must be -15 only (no extra threat_relief_on_resolve)"
    # PATROL_DONE payload agrees
    pd = _events(wd, "PATROL_DONE")
    assert pd and int(pd[-1]["payload"]["threat"]) == 45
    # patrol report agrees
    reps = sorted((wd / "reports").glob("threat_patrol_*.json"))
    assert reps and int(json.loads(reps[-1].read_text(encoding="utf-8"))["threat"]) == 45
    # the strike was cancelled
    cancels = _events(wd, "RETALIATION_CANCELLED")
    assert len(cancels) == 1
    assert cancels[0]["payload"]["retaliation_id"] == retal["id"]
    assert cancels[0]["payload"]["cancellation_id"] == cancels[0]["id"]


# ---- R3: the cancelled strike is a no-op when it comes due (no battle report) ----
def test_cancelled_strike_resolves_to_noop(wd):
    vid, retal = _boot(wd, threat=60)
    _patrol(wd, vid, "pat1")
    arrive = int(retal["execute_tick"])
    # advance to the arrival tick (+1 for safety)
    while int((_read(wd, "world.json") or {}).get("tick") or 0) < arrive + 1:
        run_tick(str(wd), "")
    # no battle came from the retaliation
    assert not list((wd / "reports").glob("battle_retal_*.json"))
    # and the world never recorded it as resolved (it was cancelled)
    w = _read(wd, "world.json")
    resolved = (w.get("retaliation") or {}).get("resolved_retaliation_events") or []
    assert retal["id"] not in resolved


# ---- R2: a lost cancel mirror is recovered from events.jsonl; the strike stays cancelled ----
def test_cancel_survives_lost_world_mirror(wd):
    vid, retal = _boot(wd, threat=60)
    _patrol(wd, vid, "pat1")
    # wipe the world cancel mirror (simulate a lost/rebuilt cache)
    w = _read(wd, "world.json")
    w.setdefault("retaliation", {})["cancelled_retaliation_events"] = []
    w["retaliation"]["pending"] = {"p1": {"retaliation_id": retal["id"], "arrive_tick": int(retal["execute_tick"])}}
    (wd / "world.json").write_text(json.dumps(w), encoding="utf-8")
    arrive = int(retal["execute_tick"])
    while int((_read(wd, "world.json") or {}).get("tick") or 0) < arrive + 1:
        run_tick(str(wd), "")
    # still no battle — the event log kept the cancel authoritative
    assert not list((wd / "reports").glob("battle_retal_*.json"))
    w = _read(wd, "world.json")
    assert retal["id"] in ((w.get("retaliation") or {}).get("cancelled_retaliation_events") or [])


def _food(wd: Path, vid: str) -> int:
    return int(_read(wd, "villages.json")["villages"][vid]["resources"]["food"])


def _tick(wd: Path) -> int:
    return int((_read(wd, "world.json") or {}).get("tick") or 0)


def _advance_to(wd: Path, target: int) -> None:
    while _tick(wd) < target:
        run_tick(str(wd), "")


def _resolve_and_report(wd: Path, arrive: int):
    _advance_to(wd, arrive + 1)
    reps = sorted((wd / "reports").glob("battle_retal_*.json"))
    return json.loads(reps[0].read_text(encoding="utf-8")) if reps else None


def _wall_level(wd: Path, vid: str) -> int:
    b = (_read(wd, "villages.json")["villages"][vid].get("buildings") or {}).get("wall")
    return int(b.get("level") or 0) if isinstance(b, dict) else int(b or 0)


# ---- R4-A: same client_request_id → charged exactly once ----
def test_duplicate_request_id_charged_once(wd):
    # food drifts by a constant production each tick; the delta-of-deltas cancels production so the
    # 10-food PATROL cost (or its absence on a dedupe) is isolated exactly.
    vid, retal = _boot(wd, threat=60, food=100)
    f0 = _food(wd, vid)
    _patrol(wd, vid, "same")      # real patrol tick: food += prod - 10
    f1 = _food(wd, vid)
    _patrol(wd, vid, "same")      # duplicate request id: food += prod - 0 (deduped)
    f2 = _food(wd, vid)
    assert (f2 - f1) - (f1 - f0) == 10, "duplicate request must NOT deduct food again"
    assert _threat(wd) == 45, "threat reduced exactly once (60 -> 45)"
    assert len(_events(wd, "PATROL_DONE")) == 1
    assert len(_events(wd, "RETALIATION_CANCELLED")) == 1


# ---- R4-B: a second PATROL with a NEW request id is a separate legit patrol (but re-cancels nothing) ----
def test_second_distinct_patrol_is_separate_and_recancels_nothing(wd):
    vid, retal = _boot(wd, threat=60, food=100)
    f0 = _food(wd, vid)
    _patrol(wd, vid, "pat1")      # cancels + threat 60->45, food += prod - 10
    f1 = _food(wd, vid)
    _patrol(wd, vid, "pat2")      # distinct request → threat 45->30, food += prod - 10, no new cancel
    f2 = _food(wd, vid)
    assert (f2 - f1) - (f1 - f0) == 0, "both distinct patrols pay the same food cost"
    assert _threat(wd) == 30, "each distinct patrol reduces threat again"
    assert len(_events(wd, "PATROL_DONE")) == 2
    assert len(_events(wd, "RETALIATION_CANCELLED")) == 1, "the strike is cancelled once, not twice"


# ==================================================================================================
# R6 — the levers change the ACTUAL battle (shared resolver), not just a projection boolean.
# The strike is left to LAND (no patrol); we build/train through the real pipeline and read the
# battle report the shared _resolve_battle produced.
# ==================================================================================================

def test_militia_trained_before_arrival_defends(wd):
    vid, retal = _boot(wd, threat=100)
    write_command(str(wd), "p1", "TRAIN", {"village_id": vid, "unit": "militia", "count": 8}, "tr1")
    run_tick(str(wd), "")  # militia completes a couple ticks later, well before arrival
    rep = _resolve_and_report(wd, int(retal["execute_tick"]))
    assert rep is not None
    assert int((rep["defender_present"] or {}).get("militia") or 0) > 0, "militia present at the battle"
    assert rep["winner"] == "DEFENDER"
    assert int((rep["losses"]["attacker"] or {}).get("militia") or 0) > 0, "defenders hurt the raiders"


def test_militia_trained_after_arrival_not_counted(wd):
    vid, retal = _boot(wd, threat=100)
    arrive = int(retal["execute_tick"])
    _advance_to(wd, arrive - 1)                       # train too late (militia dur ~2 -> completes after arrive)
    write_command(str(wd), "p1", "TRAIN", {"village_id": vid, "unit": "militia", "count": 8}, "trlate")
    rep = _resolve_and_report(wd, arrive)
    assert int((rep["defender_present"] or {}).get("militia") or 0) == 0, "militia not yet trained at battle"
    assert rep["winner"] == "ATTACKER"
    assert int((rep["losses"]["attacker"] or {}).get("militia") or 0) == 0


def test_wall_built_before_arrival_reduces_losses(wd):
    # C8.1 #5: production build path VILLAGE_BUILD_START (not legacy BUILD + env).
    vid, retal = _boot(wd, threat=100)
    write_command(str(wd), "p1", "TRAIN", {"village_id": vid, "unit": "militia", "count": 3}, "tr1")
    write_command(str(wd), "p1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "wall"}, "bw1")
    run_tick(str(wd), "")                             # wall (dur 4) + militia complete well before arrival
    rep = _resolve_and_report(wd, int(retal["execute_tick"]))
    assert _wall_level(wd, vid) == 1, "wall really raised before arrival"
    assert _events(wd, "BUILD_FINISHED"), "production build emitted a finish event"
    # shared resolver used the wall: defenders lose fewer than the wall-less control below
    assert int((rep["losses"]["defender"] or {}).get("militia") or 0) == 2


def test_wall_built_after_arrival_not_counted(wd):
    vid, retal = _boot(wd, threat=100)
    arrive = int(retal["execute_tick"])
    write_command(str(wd), "p1", "TRAIN", {"village_id": vid, "unit": "militia", "count": 3}, "tr1")
    run_tick(str(wd), "")
    _advance_to(wd, arrive - 1)                        # start the wall too late to finish (dur 4)
    write_command(str(wd), "p1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "wall"}, "bwlate")
    rep = _resolve_and_report(wd, arrive)
    assert _wall_level(wd, vid) == 0, "wall not finished by the battle"
    # no wall bonus -> defenders lose more than the wall-in-time case above (3 vs 2)
    assert int((rep["losses"]["defender"] or {}).get("militia") or 0) == 3


# ==================================================================================================
# R6/#6 — a successful early PATROL produces ONE player feed item (RETALIATION_CANCELLED), no battle
# report, technical ids only in proof, and a duplicate request produces no second feed item.
# ==================================================================================================

def _cancel_feed_items(wd: Path):
    from game.mvp.status_cli import read_status_summary
    s = read_status_summary(str(wd), player_id="p1")
    feed = s.get("player_feed") or []
    return [it for it in feed if str(it.get("kind") or "") == "RETALIATION_CANCELLED"]


def test_cancellation_makes_one_feed_item_no_battle_report(wd):
    vid, retal = _boot(wd, threat=60)
    _patrol(wd, vid, "pat1")
    items = _cancel_feed_items(wd)
    assert len(items) == 1
    it = items[0]
    assert it["title_key"] == "reports.retaliationCancelledTitle"
    assert it["summary_key"] == "reports.retaliationCancelledSummary"
    assert it["summary_params"] == {"food": 10, "before": 60, "after": 45}
    assert it["retaliation_id"] == retal["id"]
    assert it["proof"]["retaliation_id"] == retal["id"]          # technical id only in proof
    assert it["next_action"]["label_key"] == "report.action.inspect_map"
    assert not list((wd / "reports").glob("battle_retal_*.json"))  # no fight -> no battle report
    # a duplicate request adds no second feed item
    _patrol(wd, vid, "pat1")
    assert len(_cancel_feed_items(wd)) == 1


def test_cancellation_feed_keys_exist_in_en_and_cs():
    root = Path(__file__).resolve().parents[1]
    en = (root / "aurion_web" / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (root / "aurion_web" / "i18n" / "cs.js").read_text(encoding="utf-8")
    for key in ("reports.retaliationCancelledTitle", "reports.retaliationCancelledSummary",
                "report.action.inspect_map"):
        assert f'"{key}"' in en, f"missing EN catalog key {key}"
        assert f'"{key}"' in cs, f"missing CS catalog key {key}"


# ==================================================================================================
# #7 — event authority invariant: the RETALIATION_CANCELLED event drives every representation to
# agree, and a stale mirror without the event cannot cancel a live strike.
# ==================================================================================================

def test_cancellation_authority_chain_agrees(wd):
    from game.mvp.threat_retaliation_v1 import (reconstruct_retaliation_state, load_pending,
                                                defense_projection, _read_retaliation_events)
    vid, retal = _boot(wd, threat=60)
    _patrol(wd, vid, "pat1")
    rid = retal["id"]

    # 1) a RETALIATION_CANCELLED event exists for this strike
    cancels = _events(wd, "RETALIATION_CANCELLED")
    assert len(cancels) == 1 and cancels[0]["payload"]["retaliation_id"] == rid

    # 2) reconstructed-from-events cancelled ids == 3) world mirror
    evs = _read_retaliation_events(str(wd))
    recon = reconstruct_retaliation_state(evs, tick=_tick(wd))
    assert recon["cancelled_ids"] == [rid]
    w = _read(wd, "world.json")
    assert (w.get("retaliation") or {}).get("cancelled_retaliation_events") == [rid]

    # 4/5) load_pending shows NO incoming; defense projection is None (incoming=false)
    world = _read(wd, "world.json")
    villages = _read(wd, "villages.json")
    assert "p1" not in load_pending(str(wd), world, _tick(wd), reconcile=False)
    assert defense_projection(world, villages, "p1", _tick(wd)) is None

    # 6) the due RETALIATION_RESOLVE is a no-op
    _advance_to(wd, int(retal["execute_tick"]) + 1)
    assert not list((wd / "reports").glob("battle_retal_*.json"))


def test_stale_mirror_without_event_does_not_cancel(wd):
    from game.mvp.threat_retaliation_v1 import load_pending
    vid, retal = _boot(wd, threat=100)      # a live strike, never patrolled/cancelled
    rid = retal["id"]
    # inject a bogus mirror cancel with NO RETALIATION_CANCELLED event
    w = _read(wd, "world.json")
    w.setdefault("retaliation", {})["cancelled_retaliation_events"] = [rid]
    (wd / "world.json").write_text(json.dumps(w), encoding="utf-8")
    # load_pending reconciles the mirror from the event log -> the stale cancel is scrubbed
    world = _read(wd, "world.json")
    auth = load_pending(str(wd), world, _tick(wd), reconcile=True)
    assert "p1" in auth, "live strike must survive a stale mirror cancel"
    assert (world.get("retaliation") or {}).get("cancelled_retaliation_events") == []
    # and the strike really lands (a battle report is produced)
    _advance_to(wd, int(retal["execute_tick"]) + 1)
    assert list((wd / "reports").glob("battle_retal_*.json")), "un-cancelled strike must resolve"
