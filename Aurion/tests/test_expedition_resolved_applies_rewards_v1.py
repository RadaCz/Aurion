"""D1.2A/B: EXPEDITION_RESOLVED must be APPLIED, not swallowed by the feed passthrough.

Production defect (verified in D1.1): "EXPEDITION_RESOLVED" sat in the generic
informational passthrough tuple in tick_runner.apply_event, so the dedicated
handler (per-player expeditions_resolved counter, dominance record, report
fallback) was dead code, and the designed onboarding grant of key/dungeon_t1
(step_first_expedition) could never fire.

These tests drive the CANONICAL production path (REGISTER -> HERO_CREATE ->
EXPEDITION_SEND -> ARRIVED -> START -> CHOOSE... -> RESOLVED) and assert:
  - expeditions_resolved increments exactly once (not at arrival, not twice),
  - a replayed/duplicate event does not increment again,
  - the canonical expedition report is neither overwritten nor duplicated,
  - dominance expedition-clear runs when the payload carries a tier,
  - the onboarding reward chain mints key/dungeon_t1 exactly once (D1.2B).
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


def _expedition_status(wd: Path, eid: str) -> str:
    for it in _rj(wd / "expeditions.json").get("items") or []:
        if str(it.get("expedition_id") or "") == eid:
            return str(it.get("status") or "")
    return ""


def _run_tutorial_expedition(wd: Path, vid: str, idx: int = 1) -> str:
    tx = f"exp_send_{idx}"
    write_command(str(wd), PID, "EXPEDITION_SEND",
                  {"hero_id": f"hero_{PID}", "expedition_key": "tutorial_keyrun",
                   "from_village_id": vid},
                  client_request_id=tx)
    _tick(wd)
    eid = ""
    for it in _rj(wd / "expeditions.json").get("items") or []:
        if str(it.get("client_request_id") or "") == tx:
            eid = str(it.get("expedition_id") or "")
    assert eid
    for _ in range(10):
        if _expedition_status(wd, eid) != "SENT":
            break
        _tick(wd)
    write_command(str(wd), PID, "EXPEDITION_START", {"expedition_id": eid},
                  client_request_id=f"exp_start_{idx}")
    _tick(wd)
    tmpl = _rj(REPO_ROOT / "game" / "content" / "expeditions" / "tutorial_keyrun.json")
    for hop in range(8):
        if _expedition_status(wd, eid) == "RESOLVED":
            break
        cur = [it for it in _rj(wd / "expeditions.json").get("items") or []
               if str(it.get("expedition_id")) == eid][0]
        step = [s for s in tmpl["steps"] if s["id"] == cur["current_step_id"]][0]
        write_command(str(wd), PID, "EXPEDITION_CHOOSE",
                      {"expedition_id": eid, "choice_id": step["choices"][0]["id"]},
                      client_request_id=f"exp_ch_{idx}_{hop}")
        _tick(wd)
    assert _expedition_status(wd, eid) == "RESOLVED"
    return eid


def _expeditions_resolved(wd: Path) -> int:
    st = _rj(wd / "world.json").get("stats") or {}
    pp = st.get("per_player") or {}
    return int((pp.get(PID) or {}).get("expeditions_resolved") or 0)


def _items(wd: Path) -> dict:
    p = wd / "items.json"
    if not p.exists():
        return {}
    return ((_rj(p).get("players") or {}).get(PID) or {}).get("fungible") or {}


def test_expedition_resolved_not_counted_at_arrival_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup_world(wd)
    write_command(str(wd), PID, "EXPEDITION_SEND",
                  {"hero_id": f"hero_{PID}", "expedition_key": "tutorial_keyrun",
                   "from_village_id": vid},
                  client_request_id="exp_send_arr")
    _tick(wd, 5)  # travel + arrival (the legacy feed marker fires here)
    assert _expeditions_resolved(wd) == 0, \
        "arrival-time feed marker must not count as a resolution"


def test_expedition_resolved_increments_stats_exactly_once_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup_world(wd)
    eid = _run_tutorial_expedition(wd, vid)

    assert _expeditions_resolved(wd) == 1, \
        "canonical resolution must increment expeditions_resolved exactly once"

    # Idle ticks (restart-equivalent: every run_tick reloads state) do not re-count.
    _tick(wd, 3)
    assert _expeditions_resolved(wd) == 1

    # A duplicate/replayed EXPEDITION_RESOLVED event for the same expedition must
    # not increment again (applied-event identity guard).
    cur_tick = int(_rj(wd / "world.json").get("tick") or 0)
    dup = {"schema": "event_v0", "id": f"dup_resolve_{eid}", "execute_tick": cur_tick + 1,
           "type": "EXPEDITION_RESOLVED",
           "payload": {"player_id": PID, "expedition_id": eid}}
    with (wd / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(dup, sort_keys=True, separators=(",", ":")) + "\n")
    _tick(wd, 2)
    assert _expeditions_resolved(wd) == 1, "replayed event must not double-count"


def test_expedition_resolved_keeps_one_canonical_report_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup_world(wd)
    eid = _run_tutorial_expedition(wd, vid)

    canonical = wd / "reports" / f"expedition_{eid}.json"
    assert canonical.exists()
    rep = _rj(canonical)
    # The canonical report written by apply_expedition_choose is the RICH shape
    # (success/drops/loot, id == expedition_id). The event handler's compact
    # fallback (report_id/event_id/payload) must never overwrite or shadow it.
    assert str(rep.get("id") or "") == eid, "canonical report overwritten"
    assert "success" in rep and "drops" in rep, "canonical report overwritten"
    assert "event_id" not in rep, "compact per-event fallback overwrote the canonical report"

    # No second per-event report for the same canonical expedition.
    ev_ids = []
    for line in (wd / "events.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        ev = json.loads(line)
        if (ev.get("type") == "EXPEDITION_RESOLVED"
                and str((ev.get("payload") or {}).get("expedition_id") or "") == eid):
            ev_ids.append(str(ev.get("id")))
    assert ev_ids, "canonical resolution must emit EXPEDITION_RESOLVED"
    for evid in ev_ids:
        assert not (wd / "reports" / f"expedition_{evid}.json").exists(), \
            "duplicate per-event report written for a canonical expedition"


def test_expedition_resolved_dominance_runs_with_tier_v1(tmp_path: Path) -> None:
    """Dominance runs when the tier payload exists — for a canonical RESOLVED
    expedition, inside the same exactly-once identity guard as the stats
    (D1.2.1: events without a canonical backing never award dominance)."""
    wd = tmp_path / "w"
    wd.mkdir()
    _setup_world(wd)
    exp_doc = {"schema": "expeditions_v1", "items": [{
        "expedition_id": "exp_dom_1", "owner_id": PID, "hero_id": f"hero_{PID}",
        "expedition_key": "tutorial_keyrun", "status": "RESOLVED", "claimed": False,
    }]}
    (wd / "expeditions.json").write_text(json.dumps(exp_doc, indent=2, sort_keys=True) + "\n",
                                         encoding="utf-8")
    world = _rj(wd / "world.json")
    world.setdefault("params", {})["dominance_enabled"] = True
    players = _rj(wd / "players.json")
    villages = _rj(wd / "villages.json")
    ev = {"schema": "event_v0", "id": "ev_dom_1", "execute_tick": 1,
          "type": "EXPEDITION_RESOLVED",
          "payload": {"player_id": PID, "expedition_id": "exp_dom_1", "tier": 2}}
    res = apply_event(world, players, villages, ev, wd / "reports")
    assert res.get("applied") is True
    dmap = (world.get("stats") or {}).get("dominance_points_by_player") or {}
    assert int(dmap.get(PID) or 0) > 0, \
        "dominance expedition-clear must run when tier payload exists"
    # A tier-bearing event WITHOUT canonical backing must not award dominance.
    ev2 = {"schema": "event_v0", "id": "ev_dom_2", "execute_tick": 1,
           "type": "EXPEDITION_RESOLVED",
           "payload": {"player_id": PID, "tier": 3}}
    before = int(dmap.get(PID) or 0)
    apply_event(world, players, villages, ev2, wd / "reports")
    dmap2 = (world.get("stats") or {}).get("dominance_points_by_player") or {}
    assert int(dmap2.get(PID) or 0) == before, \
        "unbacked event must not award dominance"


def test_first_expedition_grants_t1_key_exactly_once_v1(tmp_path: Path) -> None:
    """D1.2B: designed onboarding chain, production commands only.

    farm(1) + 5 militia + first resolved expedition -> step_first_expedition ->
    key/dungeon_t1 minted exactly once; extra ticks/restart do not re-mint.
    """
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup_world(wd)

    # Build farm (wait for resources), train 5 militia — real commands.
    for _ in range(30):
        vmap = _rj(wd / "villages.json")["villages"]
        r = vmap[vid].get("resources") or {}
        if (int(r.get("wood") or 0) >= 2 and int(r.get("clay") or 0) >= 2
                and int(r.get("iron") or 0) >= 1 and int(r.get("food") or 0) >= 1):
            break
        _tick(wd)
    # The onboarding step_build_farm requires buildings.crop_field (ring-slot key);
    # "farm" is only display copy and posts a building that satisfies nothing, so the
    # onboarding chain would wedge at step_index 1 and never reach step_first_expedition
    # (the designed t1-key source). Post crop_field, matching the real client
    # (next_action_chip.js posts building:"crop_field").
    write_command(str(wd), PID, "VILLAGE_BUILD_START",
                  {"village_id": vid, "building": "crop_field"}, client_request_id="farm")
    # 2026-07-13 Round 3 friction rebase: build_duration_ticks(1) = 5 (was 4).
    # Bump the wait window so finalize lands inside the tick range.
    _tick(wd, 7)
    assert int((_rj(wd / "villages.json")["villages"][vid]["buildings"] or {}).get("crop_field") or 0) >= 1
    # 2026-07-13 Round 3: militia now costs 2/2/1/1 per unit. Top up before TRAIN
    # so the onboarding chain doesn't stall at zero militia.
    import json as _json
    _vmap = _json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    _v = (_vmap.get("villages") or {}).get(vid) or {}
    _res = _v.get("resources") or {}
    _res["wood"] = max(int(_res.get("wood") or 0), 100)
    _res["clay"] = max(int(_res.get("clay") or 0), 100)
    _res["iron"] = max(int(_res.get("iron") or 0), 50)
    _res["food"] = max(int(_res.get("food") or 0), 50)
    _v["resources"] = _res
    _vmap["villages"][vid] = _v
    (wd / "villages.json").write_text(
        _json.dumps(_vmap, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    write_command(str(wd), PID, "TRAIN",
                  {"village_id": vid, "unit": "militia", "count": 5}, client_request_id="train5")
    _tick(wd, 3)

    assert int(_items(wd).get("key/dungeon_t1") or 0) == 0
    _run_tutorial_expedition(wd, vid)
    _tick(wd, 2)  # allow ux step advance + reward claim
    # #24: doing the first expedition now hands the player USABLE tier-1 keys — both the onboarding
    # milestone (step_first_expedition) AND the tutorial expedition's own drop mint key/dungeon_t1
    # (it used to mint a useless t2), so a fresh player can immediately open the reachable tier-1
    # dungeons the guided quest t2_spend_dungeon_key sends them to. Floor is 2 (onboarding + drop);
    # the tier_1 bonus roll may add one more.
    after = int(_items(wd).get("key/dungeon_t1") or 0)
    assert after >= 2, \
        f"first expedition must grant usable t1 keys (onboarding + expedition drop); got {after}"

    _tick(wd, 4)
    # exactly-once: extra ticks must NOT re-mint any key source (idempotent reward application).
    assert int(_items(wd).get("key/dungeon_t1") or 0) == after, \
        "extra ticks must not re-mint the keys"
