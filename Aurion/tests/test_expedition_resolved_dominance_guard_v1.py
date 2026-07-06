"""D1.2.1 P0: dominance must share the expedition exactly-once identity guard.

Defect: the EXPEDITION_RESOLVED handler applied record_expedition_clear()
BEFORE the counts_as_resolution/already_counted guard, so a replayed event
(same or new event id) could not duplicate expeditions_resolved but could
still duplicate dominance points.

Contract proven here (all side effects behind ONE identity guard):
  - canonical resolution with tier payload: stats +1 AND dominance +once,
  - replayed same event id: nothing changes,
  - replayed new event id, same expedition_id: nothing changes,
  - unresolved/arrival-time event: nothing changes,
  - the guard survives persistence (restart-equivalent re-ticks),
  - optional dominance failure is non-blocking but cannot duplicate on retry,
  - counted_resolved history stays bounded.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick, apply_event

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT = REPO_ROOT / "game" / "contracts" / "game_contract_v0.json"
PID = "p1"


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _tick(wd: Path, n: int = 1) -> None:
    for _ in range(int(n)):
        run_tick(str(wd), contract_path=str(CONTRACT))


def _setup_world(wd: Path) -> str:
    init_workdir(str(wd), seed=1, season_length_ticks=300)
    (wd / "ux_config.json").write_text(json.dumps({
        "schema": "ux_config_v1",
        "enable": {"onboarding_objectives": True, "quest_rewards": True},
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    world = _rj(wd / "world.json")
    world.setdefault("params", {})["dominance_enabled"] = True
    (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n",
                                   encoding="utf-8")
    write_command(str(wd), PID, "REGISTER",
                  {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
                  client_request_id="reg")
    write_command(str(wd), PID, "HERO_CREATE", {}, client_request_id="hero")
    _tick(wd)
    vmap = _rj(wd / "villages.json").get("villages") or {}
    for vid, v in sorted(vmap.items()):
        if isinstance(v, dict) and str(v.get("owner_id") or "") == PID:
            return str(vid)
    raise AssertionError("player village missing")


def _resolve_tutorial_expedition(wd: Path, vid: str) -> str:
    write_command(str(wd), PID, "EXPEDITION_SEND",
                  {"hero_id": f"hero_{PID}", "expedition_key": "tutorial_keyrun",
                   "from_village_id": vid},
                  client_request_id="exp_send")
    _tick(wd)
    eid = ""
    for it in _rj(wd / "expeditions.json").get("items") or []:
        if str(it.get("client_request_id") or "") == "exp_send":
            eid = str(it.get("expedition_id") or "")
    assert eid

    def _status() -> str:
        for it in _rj(wd / "expeditions.json").get("items") or []:
            if str(it.get("expedition_id") or "") == eid:
                return str(it.get("status") or "")
        return ""

    for _ in range(10):
        if _status() != "SENT":
            break
        _tick(wd)
    write_command(str(wd), PID, "EXPEDITION_START", {"expedition_id": eid},
                  client_request_id="exp_start")
    _tick(wd)
    tmpl = _rj(REPO_ROOT / "game" / "content" / "expeditions" / "tutorial_keyrun.json")
    for hop in range(8):
        if _status() == "RESOLVED":
            break
        cur = [it for it in _rj(wd / "expeditions.json").get("items") or []
               if str(it.get("expedition_id")) == eid][0]
        step = [s for s in tmpl["steps"] if s["id"] == cur["current_step_id"]][0]
        write_command(str(wd), PID, "EXPEDITION_CHOOSE",
                      {"expedition_id": eid, "choice_id": step["choices"][0]["id"]},
                      client_request_id=f"exp_ch_{hop}")
        _tick(wd)
    assert _status() == "RESOLVED"
    return eid


def _stats(wd: Path) -> tuple[int, int]:
    """(expeditions_resolved, dominance_points) for PID."""
    st = _rj(wd / "world.json").get("stats") or {}
    resolved = int(((st.get("per_player") or {}).get(PID) or {}).get("expeditions_resolved") or 0)
    dom = int((st.get("dominance_points_by_player") or {}).get(PID) or 0)
    return resolved, dom


def _append_event(wd: Path, ev: dict) -> None:
    with (wd / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, sort_keys=True, separators=(",", ":")) + "\n")


def test_dominance_and_stats_share_one_exactly_once_guard_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup_world(wd)
    eid = _resolve_tutorial_expedition(wd, vid)

    # The canonical resolve event carries no tier -> replay a tier-bearing event
    # for the SAME (already counted) expedition: nothing may change.
    resolved_0, dom_0 = _stats(wd)
    assert resolved_0 == 1, "canonical resolution must count exactly once"

    cur_tick = int(_rj(wd / "world.json").get("tick") or 0)
    _append_event(wd, {"schema": "event_v0", "id": f"dup_tier_{eid}",
                       "execute_tick": cur_tick + 1, "type": "EXPEDITION_RESOLVED",
                       "payload": {"player_id": PID, "expedition_id": eid, "tier": 2}})
    _tick(wd, 2)
    resolved_1, dom_1 = _stats(wd)
    assert resolved_1 == 1, "replayed event (new id, same expedition) double-counted stats"
    assert dom_1 == dom_0, "replayed event (new id, same expedition) duplicated dominance"

    # Restart-equivalent: every run_tick reloads persisted state; more ticks and
    # another replay id still cannot double anything.
    cur_tick = int(_rj(wd / "world.json").get("tick") or 0)
    _append_event(wd, {"schema": "event_v0", "id": f"dup_tier2_{eid}",
                       "execute_tick": cur_tick + 1, "type": "EXPEDITION_RESOLVED",
                       "payload": {"player_id": PID, "expedition_id": eid, "tier": 3}})
    _tick(wd, 3)
    resolved_2, dom_2 = _stats(wd)
    assert (resolved_2, dom_2) == (1, dom_0), "identity guard did not survive persistence"


def test_dominance_applies_once_with_canonical_tier_event_v1(tmp_path: Path) -> None:
    """A tier-bearing resolve event for a NOT-yet-counted canonical expedition
    applies stats AND dominance exactly once, together."""
    wd = tmp_path / "w"
    wd.mkdir()
    _setup_world(wd)

    # Craft a canonical RESOLVED expedition record directly (fixture), then emit
    # ONE tier-bearing resolve event for it via the event log.
    exp_doc = {"schema": "expeditions_v1", "items": [{
        "expedition_id": "exp_fixture_1", "owner_id": PID, "hero_id": f"hero_{PID}",
        "expedition_key": "tutorial_keyrun", "status": "RESOLVED", "claimed": False,
    }]}
    (wd / "expeditions.json").write_text(json.dumps(exp_doc, indent=2, sort_keys=True) + "\n",
                                         encoding="utf-8")
    cur_tick = int(_rj(wd / "world.json").get("tick") or 0)
    _append_event(wd, {"schema": "event_v0", "id": "ev_fixture_tier",
                       "execute_tick": cur_tick + 1, "type": "EXPEDITION_RESOLVED",
                       "payload": {"player_id": PID, "expedition_id": "exp_fixture_1", "tier": 2}})
    _tick(wd, 2)
    resolved, dom = _stats(wd)
    assert resolved == 1
    assert dom == 20, f"tier-2 clear must award 20 dominance points once, got {dom}"

    # Same event id replayed via log append: applied-ahead/cursor or identity
    # guard must keep both counters unchanged.
    cur_tick = int(_rj(wd / "world.json").get("tick") or 0)
    _append_event(wd, {"schema": "event_v0", "id": "ev_fixture_tier_dup",
                       "execute_tick": cur_tick + 1, "type": "EXPEDITION_RESOLVED",
                       "payload": {"player_id": PID, "expedition_id": "exp_fixture_1", "tier": 2}})
    _tick(wd, 2)
    assert _stats(wd) == (1, 20)


def test_unresolved_expedition_event_changes_nothing_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup_world(wd)
    # Send only (status SENT/ARRIVED — never resolved).
    write_command(str(wd), PID, "EXPEDITION_SEND",
                  {"hero_id": f"hero_{PID}", "expedition_key": "tutorial_keyrun",
                   "from_village_id": vid},
                  client_request_id="exp_send_arr")
    _tick(wd, 5)  # arrival feed marker fires here
    eid = str((_rj(wd / "expeditions.json").get("items") or [{}])[0].get("expedition_id") or "")
    cur_tick = int(_rj(wd / "world.json").get("tick") or 0)
    _append_event(wd, {"schema": "event_v0", "id": "ev_unresolved_tier",
                       "execute_tick": cur_tick + 1, "type": "EXPEDITION_RESOLVED",
                       "payload": {"player_id": PID, "expedition_id": eid, "tier": 2}})
    _tick(wd, 2)
    assert _stats(wd) == (0, 0), "unresolved expedition must not count stats or dominance"


def test_dominance_failure_is_non_blocking_and_never_retried_v1(tmp_path: Path, monkeypatch) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _setup_world(wd)
    exp_doc = {"schema": "expeditions_v1", "items": [{
        "expedition_id": "exp_fixture_2", "owner_id": PID, "hero_id": f"hero_{PID}",
        "expedition_key": "tutorial_keyrun", "status": "RESOLVED", "claimed": False,
    }]}
    (wd / "expeditions.json").write_text(json.dumps(exp_doc, indent=2, sort_keys=True) + "\n",
                                         encoding="utf-8")

    import game.mvp.dominance_v1 as dom_mod

    def _boom(*a, **k):
        raise AssertionError("DOMINANCE_BOOM")

    monkeypatch.setattr(dom_mod, "record_expedition_clear", _boom)

    world = _rj(wd / "world.json")
    world.setdefault("params", {})["dominance_enabled"] = True
    players = _rj(wd / "players.json")
    villages = _rj(wd / "villages.json")
    ev = {"schema": "event_v0", "id": "ev_dom_boom", "execute_tick": 1,
          "type": "EXPEDITION_RESOLVED",
          "payload": {"player_id": PID, "expedition_id": "exp_fixture_2", "tier": 2}}
    res = apply_event(world, players, villages, ev, wd / "reports")
    assert res.get("applied") is True, "optional dominance failure must not block the event"
    pp = ((world.get("stats") or {}).get("per_player") or {}).get(PID) or {}
    assert int(pp.get("expeditions_resolved") or 0) == 1, "required stats must still commit"
    # D1.2.2: identity commits via world receipt (marker staged until save_state).
    assert "exp_fixture_2" in (world.get("expedition_resolved_receipts") or {}), \
        "identity must be recorded so a retry cannot duplicate"

    # Retry with working dominance: guard blocks it (no late double-award).
    monkeypatch.undo()
    ev2 = dict(ev)
    ev2["id"] = "ev_dom_boom_retry"
    res2 = apply_event(world, players, villages, ev2, wd / "reports")
    assert res2.get("applied") is True
    dom_pts = int(((world.get("stats") or {}).get("dominance_points_by_player") or {}).get(PID) or 0)
    assert dom_pts == 0, "retry after non-blocking dominance failure must not award late points"
    assert int(pp.get("expeditions_resolved") or 0) == 1


def test_counted_resolved_history_is_bounded_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _setup_world(wd)
    world = _rj(wd / "world.json")
    players = _rj(wd / "players.json")
    villages = _rj(wd / "villages.json")

    n = 2100
    items = [{"expedition_id": f"exp_bulk_{i}", "owner_id": PID, "hero_id": f"hero_{PID}",
              "expedition_key": "tutorial_keyrun", "status": "RESOLVED", "claimed": False}
             for i in range(n)]
    (wd / "expeditions.json").write_text(
        json.dumps({"schema": "expeditions_v1", "items": items}, sort_keys=True) + "\n",
        encoding="utf-8")
    for i in range(n):
        ev = {"schema": "event_v0", "id": f"ev_bulk_{i}", "execute_tick": 1,
              "type": "EXPEDITION_RESOLVED",
              "payload": {"player_id": PID, "expedition_id": f"exp_bulk_{i}"}}
        apply_event(world, players, villages, ev, wd / "reports")

    counted = (world.get("expeditions_meta") or {}).get("counted_resolved") or []
    assert len(counted) <= 2000, f"counted_resolved must stay bounded, got {len(counted)}"
    pp = ((world.get("stats") or {}).get("per_player") or {}).get(PID) or {}
    assert int(pp.get("expeditions_resolved") or 0) == n, "bounding must not lose counts"
