"""D1.2.2 P0: expedition resolved side effects must be DURABLY exactly-once.

Defect (fixed): expeditions_meta.counted_resolved kept only the last 2000 ids;
marker-on-record could commit before world.json (crash -> lost reward).

Canonical fix: world.expedition_resolved_receipts is the commit anchor (flushed
with stats in save_state); expedition record marker is a repairable projection
flushed AFTER world.json. Orphan marker without receipt recovers on encounter;
receipt without marker blocks double-count; marker repair requires encounter.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import (
    init_workdir, run_tick, apply_event, save_state,
    abort_expedition_marker_staging, _EXPEDITION_MARKER_STAGING,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT = REPO_ROOT / "game" / "contracts" / "game_contract_v0.json"
PID = "p1"


@pytest.fixture(autouse=True)
def _clear_expedition_marker_staging() -> None:
    yield
    _EXPEDITION_MARKER_STAGING.clear()


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _tick(wd: Path, n: int = 1) -> None:
    for _ in range(int(n)):
        run_tick(str(wd), contract_path=str(CONTRACT))


def _setup_world(wd: Path) -> None:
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
    _tick(wd)


def _record(eid: str) -> dict:
    return {"expedition_id": eid, "owner_id": PID, "hero_id": f"hero_{PID}",
            "expedition_key": "tutorial_keyrun", "status": "RESOLVED", "claimed": False}


def _write_expeditions(wd: Path, records: list) -> None:
    (wd / "expeditions.json").write_text(
        json.dumps({"schema": "expeditions_v1", "items": records}, sort_keys=True) + "\n",
        encoding="utf-8")


def _stats(world: dict) -> tuple[int, int]:
    st = world.get("stats") or {}
    resolved = int(((st.get("per_player") or {}).get(PID) or {}).get("expeditions_resolved") or 0)
    dom = int((st.get("dominance_points_by_player") or {}).get(PID) or 0)
    return resolved, dom


def _ev(eid: str, ev_id: str, *, tier: int = 0, execute_tick: int = 1) -> dict:
    payload = {"player_id": PID, "expedition_id": eid}
    if tier:
        payload["tier"] = tier
    return {"schema": "event_v0", "id": ev_id, "execute_tick": execute_tick,
            "type": "EXPEDITION_RESOLVED", "payload": payload}


def test_replay_after_2000_plus_identities_is_still_a_noop_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _setup_world(wd)
    world = _rj(wd / "world.json")
    players = _rj(wd / "players.json")
    villages = _rj(wd / "villages.json")

    # 1) resolve/count expedition A (with tier -> dominance applies once).
    n = 2050
    records = [_record("exp_A")] + [_record(f"exp_bulk_{i}") for i in range(n)]
    _write_expeditions(wd, records)
    res = apply_event(world, players, villages, _ev("exp_A", "ev_A", tier=2), wd / "reports")
    assert res.get("applied") is True
    assert _stats(world) == (1, 20)

    # 2) process >2000 distinct later expedition identities.
    for i in range(n):
        apply_event(world, players, villages,
                    _ev(f"exp_bulk_{i}", f"ev_bulk_{i}"), wd / "reports")
    resolved, dom = _stats(world)
    assert resolved == 1 + n and dom == 20

    # Disk unchanged before commit (in-memory receipt + staged marker only).
    rec_pre = [it for it in _rj(wd / "expeditions.json").get("items") or []
               if it.get("expedition_id") == "exp_A"][0]
    assert not rec_pre.get("resolved_effects_applied"), "marker must not hit disk before save_state"
    assert "exp_A" not in (_rj(wd / "world.json").get("expedition_resolved_receipts") or {})

    # 3) replay A with the SAME event id.
    apply_event(world, players, villages, _ev("exp_A", "ev_A", tier=2), wd / "reports")
    assert _stats(world) == (1 + n, 20), "same-id replay after >2000 identities double-counted"

    # 4) replay A with a NEW event id.
    apply_event(world, players, villages, _ev("exp_A", "ev_A_replay", tier=2), wd / "reports")
    assert _stats(world) == (1 + n, 20), "new-id replay after >2000 identities double-counted"

    # 5) restart: persist world + expeditions state, reload from disk, replay again.
    save_state(str(wd), world, players, villages)
    world2 = _rj(wd / "world.json")
    players2 = _rj(wd / "players.json")
    villages2 = _rj(wd / "villages.json")
    apply_event(world2, players2, villages2, _ev("exp_A", "ev_A_after_restart", tier=3),
                wd / "reports")
    assert _stats(world2) == (1 + n, 20), "replay after restart double-counted"

    # 6) durable marker + world receipt committed together.
    rec = [it for it in _rj(wd / "expeditions.json").get("items") or []
           if it.get("expedition_id") == "exp_A"][0]
    assert rec.get("resolved_effects_applied") is True
    assert str(rec.get("resolved_effects_event_id") or "") == "ev_A"
    assert "exp_A" in (_rj(wd / "world.json").get("expedition_resolved_receipts") or {})


def test_canonical_resolution_sets_durable_marker_v1(tmp_path: Path) -> None:
    """The real production path (commands + ticks) sets the marker on the record."""
    wd = tmp_path / "w"
    wd.mkdir()
    _setup_world(wd)
    write_command(str(wd), PID, "HERO_CREATE", {}, client_request_id="hero")
    _tick(wd)
    vmap = _rj(wd / "villages.json").get("villages") or {}
    vid = next(k for k, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == PID)
    write_command(str(wd), PID, "EXPEDITION_SEND",
                  {"hero_id": f"hero_{PID}", "expedition_key": "tutorial_keyrun",
                   "from_village_id": vid},
                  client_request_id="exp_send")
    _tick(wd)
    eid = str((_rj(wd / "expeditions.json").get("items") or [{}])[0].get("expedition_id") or "")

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

    rec = [it for it in _rj(wd / "expeditions.json").get("items") or []
           if it.get("expedition_id") == eid][0]
    assert rec.get("resolved_effects_applied") is True, \
        "canonical resolution must persist the durable applied marker"
    world = _rj(wd / "world.json")
    assert _stats(world)[0] == 1

    # #24: the tutorial expedition mints its tier-1 dungeon key exactly once. Anything that mints on
    # every resolution replay would let a player farm free dungeon keys by restarting the world.
    def _t1_keys() -> int:
        idoc = _rj(wd / "items.json")
        return int((((idoc.get("players") or {}).get(PID) or {}).get("fungible") or {}).get("key/dungeon_t1") or 0)
    keys_after_resolve = _t1_keys()
    assert keys_after_resolve >= 1, "canonical tutorial_keyrun success must mint key/dungeon_t1"

    # Restart-equivalent replay via the event log: stats AND the minted key stay exactly once.
    cur_tick = int(world.get("tick") or 0)
    with (wd / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(_ev(eid, "ev_manual_replay", execute_tick=cur_tick + 1),
                           sort_keys=True, separators=(",", ":")) + "\n")
    _tick(wd, 2)
    assert _stats(_rj(wd / "world.json"))[0] == 1
    assert _t1_keys() == keys_after_resolve, "resolution replay must not re-mint the dungeon key"


def test_legacy_counted_list_migrates_to_record_marker_v1(tmp_path: Path) -> None:
    """Migration: ids already in expeditions_meta.counted_resolved are treated as
    applied; the durable marker is materialized when the record is encountered
    during event processing; no historical replay of stats or dominance."""
    wd = tmp_path / "w"
    wd.mkdir()
    _setup_world(wd)
    world = _rj(wd / "world.json")
    players = _rj(wd / "players.json")
    villages = _rj(wd / "villages.json")

    _write_expeditions(wd, [_record("exp_legacy")])
    # Legacy world state: counted in the old bounded list, record has no marker.
    world.setdefault("expeditions_meta", {})["counted_resolved"] = ["exp_legacy"]
    world.setdefault("stats", {}).setdefault("per_player", {})[PID] = {"expeditions_resolved": 1}

    apply_event(world, players, villages, _ev("exp_legacy", "ev_legacy_replay", tier=2),
                wd / "reports")
    assert _stats(world) == (1, 0), "legacy-counted expedition must not replay stats/dominance"
    save_state(str(wd), world, players, villages)
    rec = [it for it in _rj(wd / "expeditions.json").get("items") or []
           if it.get("expedition_id") == "exp_legacy"][0]
    assert rec.get("resolved_effects_applied") is True, \
        "marker must be materialized from the legacy list during event processing"
    assert "exp_legacy" in (_rj(wd / "world.json").get("expedition_resolved_receipts") or {})


def test_crash_before_save_state_replay_counts_exactly_once_v1(tmp_path: Path) -> None:
    """Crash after in-memory apply but before save_state: disk unchanged, replay counts once."""
    wd = tmp_path / "w"
    wd.mkdir()
    _setup_world(wd)
    world = _rj(wd / "world.json")
    players = _rj(wd / "players.json")
    villages = _rj(wd / "villages.json")
    _write_expeditions(wd, [_record("exp_crash")])
    before = _rj(wd / "world.json")
    assert _stats(before) == (0, 0)

    apply_event(world, players, villages, _ev("exp_crash", "ev_crash", tier=1), wd / "reports")
    assert _stats(world) == (1, 10)
    assert _stats(_rj(wd / "world.json")) == (0, 0), "crash: world must not persist early"
    assert not (_rj(wd / "expeditions.json").get("items") or [{}])[0].get("resolved_effects_applied")

    world2 = _rj(wd / "world.json")
    players2 = _rj(wd / "players.json")
    villages2 = _rj(wd / "villages.json")
    apply_event(world2, players2, villages2, _ev("exp_crash", "ev_crash", tier=1), wd / "reports")
    assert _stats(world2) == (1, 10), "replay after crash must not double-count"
    save_state(str(wd), world2, players2, villages2)
    apply_event(world2, players2, villages2, _ev("exp_crash", "ev_crash_replay", tier=1), wd / "reports")
    assert _stats(world2) == (1, 10), "post-commit replay must be noop"
    assert "exp_crash" in (_rj(wd / "world.json").get("expedition_resolved_receipts") or {})


def test_orphan_marker_without_world_receipt_recovers_reward_v1(tmp_path: Path) -> None:
    """Pre-D1.2.2 partial crash: marker on record but no receipt/stats -> recover on replay."""
    wd = tmp_path / "w"
    wd.mkdir()
    _setup_world(wd)
    world = _rj(wd / "world.json")
    players = _rj(wd / "players.json")
    villages = _rj(wd / "villages.json")
    rec = _record("exp_orphan")
    rec["resolved_effects_applied"] = True
    rec["resolved_effects_event_id"] = "ev_old"
    _write_expeditions(wd, [rec])

    apply_event(world, players, villages, _ev("exp_orphan", "ev_recover", tier=2), wd / "reports")
    assert _stats(world) == (1, 20), "orphan marker without receipt must recover lost stats"
    save_state(str(wd), world, players, villages)
    apply_event(world, players, villages, _ev("exp_orphan", "ev_recover2", tier=2), wd / "reports")
    assert _stats(world) == (1, 20), "after commit replay must not double-count"


def test_deleted_expedition_record_world_receipt_blocks_double_count_v1(tmp_path: Path) -> None:
    """World receipt survives record removal; replay must not re-award."""
    wd = tmp_path / "w"
    wd.mkdir()
    _setup_world(wd)
    world = _rj(wd / "world.json")
    players = _rj(wd / "players.json")
    villages = _rj(wd / "villages.json")
    _write_expeditions(wd, [_record("exp_gone")])
    apply_event(world, players, villages, _ev("exp_gone", "ev_gone", tier=1), wd / "reports")
    save_state(str(wd), world, players, villages)
    assert _stats(world) == (1, 10)
    _write_expeditions(wd, [])  # simulate record loss (no production delete path found)

    world2 = _rj(wd / "world.json")
    players2 = _rj(wd / "players.json")
    villages2 = _rj(wd / "villages.json")
    apply_event(world2, players2, villages2, _ev("exp_gone", "ev_gone_replay", tier=1), wd / "reports")
    assert _stats(world2) == (1, 10), "receipt without record must still block double-count"
    abort_expedition_marker_staging(str(wd))
