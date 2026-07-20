"""D1.2C/D: DUNGEON_RAID must validate the squad BEFORE consuming a dungeon key.

Production defect (verified in D1.1): apply_dungeon_raid consumed the required
key and created an ACTIVE run inside get_dungeon_run() BEFORE validating that
the attacker village owns the requested troops, so a rejected raid burned the
key silently (and emitted no COMMAND_REJECTED event).

Contract proven here:
  - insufficient troops  -> rejected, key unchanged, no run, rejection event,
  - invalid from_village -> rejected, key unchanged, no run,
  - malformed troops     -> rejected, key unchanged, no run,
  - valid raid           -> key consumed exactly once, one run; duplicate tx
                            does not consume another key,
  - same-tick contention -> one key cannot open two dungeons; the loser is
                            rejected cleanly and the key never goes negative.

Key/troop seeding follows the existing fixture contracts
(tests/test_map_guidance_v1.py items.json seed; villages.json troops as in
tests/test_dungeon_reward_mints_hero_gear_with_rarity_v1.py).
"""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT = REPO_ROOT / "game" / "contracts" / "game_contract_v0.json"
PID = "p1"
# Tier-1 dungeon POIs for world seed 1 (map_generator is deterministic).
POI_A = (6, 0)
POI_B = (-6, -1)


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _tick(wd: Path, n: int = 1) -> None:
    for _ in range(int(n)):
        run_tick(str(wd), contract_path=str(CONTRACT))


def _keys(wd: Path, item: str = "key/dungeon_t1") -> int:
    p = wd / "items.json"
    if not p.exists():
        return 0
    fung = ((_rj(p).get("players") or {}).get(PID) or {}).get("fungible") or {}
    return int(fung.get(item) or 0)


def _runs(wd: Path) -> dict:
    p = wd / "dungeon_runs.json"
    if not p.exists():
        return {}
    return _rj(p).get("runs") or {}


def _rejection_events(wd: Path) -> list:
    out = []
    p = wd / "events.jsonl"
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        ev = json.loads(line)
        if (ev.get("type") == "COMMAND_REJECTED"
                and str((ev.get("payload") or {}).get("command_type") or "") == "DUNGEON_RAID"):
            out.append(ev.get("payload") or {})
    return out


def _setup(wd: Path, *, militia: int = 20, t1_keys: int = 1) -> str:
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    (wd / "world_config.json").write_text(json.dumps({
        "schema": "world_config_v1",
        "dungeon": {"run_enabled": True,
                    # 2026-07-20: the live path now enforces the squad cap (P10
                    # transplant). These pins predate the cap and their subject is
                    # keys/gear/determinism, not party size — with a legal party they
                    # could not win room 1 at all (P1). Opt out explicitly via config;
                    # the cap itself is pinned by test_contract_art7_* tests.
                    "squad_cap": 99},
        "pve": {"require_dungeon_key": True},
    }, sort_keys=True) + "\n", encoding="utf-8")
    write_command(str(wd), PID, "REGISTER",
                  {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
                  client_request_id="reg")
    _tick(wd)
    vmap = _rj(wd / "villages.json")
    vid = next(k for k, v in (vmap.get("villages") or {}).items()
               if isinstance(v, dict) and v.get("owner_id") == PID)
    if militia:
        vmap["villages"][vid]["troops"] = {"militia": int(militia), "archer": 0}
        (wd / "villages.json").write_text(json.dumps(vmap, indent=2, sort_keys=True) + "\n",
                                          encoding="utf-8")
    if t1_keys:
        (wd / "items.json").write_text(json.dumps({
            "schema": "items_v1",
            "players": {PID: {"fungible": {"key/dungeon_t1": int(t1_keys)}}},
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return str(vid)


def test_insufficient_troops_preserves_key_and_creates_no_run_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup(wd, militia=20, t1_keys=1)
    write_command(str(wd), PID, "DUNGEON_RAID",
                  {"x": POI_A[0], "y": POI_A[1], "troops": {"militia": 9999},
                   "choice": "hold", "from_village_id": vid},
                  client_request_id="raid_toobig")
    _tick(wd)
    assert _keys(wd) == 1, "rejected raid must not consume the key"
    assert _runs(wd) == {}, "rejected raid must not create a run"
    rej = _rejection_events(wd)
    assert any(str(p.get("reason") or "") == "not_enough_troops" for p in rej), \
        f"player needs a meaningful rejection event, got {rej}"


def test_invalid_from_village_preserves_key_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _setup(wd, militia=20, t1_keys=1)
    write_command(str(wd), PID, "DUNGEON_RAID",
                  {"x": POI_A[0], "y": POI_A[1], "troops": {"militia": 5},
                   "choice": "hold", "from_village_id": "v_bogus"},
                  client_request_id="raid_bogus_village")
    _tick(wd)
    assert _keys(wd) == 1
    assert _runs(wd) == {}


def test_malformed_troops_preserve_key_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup(wd, militia=20, t1_keys=1)
    for i, troops in enumerate(({"militia": -5}, {"militia": "abc"}, {"ghost_unit": 3})):
        write_command(str(wd), PID, "DUNGEON_RAID",
                      {"x": POI_A[0], "y": POI_A[1], "troops": troops,
                       "choice": "hold", "from_village_id": vid},
                      client_request_id=f"raid_malformed_{i}")
        _tick(wd)
        assert _keys(wd) == 1, f"malformed troops {troops} consumed the key"
        assert _runs(wd) == {}, f"malformed troops {troops} created a run"


def test_valid_raid_consumes_key_once_and_dup_tx_is_noop_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup(wd, militia=20, t1_keys=1)
    write_command(str(wd), PID, "DUNGEON_RAID",
                  {"x": POI_A[0], "y": POI_A[1], "troops": {"militia": 20},
                   "choice": "hold", "from_village_id": vid},
                  client_request_id="raid_ok")
    _tick(wd)
    assert _keys(wd) == 0, "valid raid must consume the key exactly once"
    runs = _runs(wd)
    assert len(runs) == 1
    run = next(iter(runs.values()))
    assert bool(run.get("key_consumed")) is True

    # Duplicate command with the SAME tx id: writer-level dedupe, nothing changes.
    write_command(str(wd), PID, "DUNGEON_RAID",
                  {"x": POI_A[0], "y": POI_A[1], "troops": {"militia": 20},
                   "choice": "hold", "from_village_id": vid},
                  client_request_id="raid_ok")
    _tick(wd)
    assert _keys(wd) == 0
    assert len(_runs(wd)) == 1


def test_get_before_command_does_not_change_outcome_v1(tmp_path: Path) -> None:
    """D1.2.1: a read (read_dungeon_run) before the command neither reserves nor
    consumes anything — the subsequent DUNGEON_RAID behaves exactly as without it."""
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup(wd, militia=20, t1_keys=1)
    from game.mvp.dungeon_raid import read_dungeon_run
    assert read_dungeon_run(str(wd), PID, POI_A[0], POI_A[1]) is None
    assert _keys(wd) == 1 and _runs(wd) == {}, "read must not reserve or consume"

    write_command(str(wd), PID, "DUNGEON_RAID",
                  {"x": POI_A[0], "y": POI_A[1], "troops": {"militia": 20},
                   "choice": "hold", "from_village_id": vid},
                  client_request_id="raid_after_get")
    _tick(wd)
    assert _keys(wd) == 0, "command after read must consume the key exactly once"
    assert len(_runs(wd)) == 1
    run = read_dungeon_run(str(wd), PID, POI_A[0], POI_A[1])
    assert run is not None and bool(run.get("key_consumed")) is True


def test_same_tick_one_key_cannot_open_two_dungeons_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup(wd, militia=20, t1_keys=1)
    # Two raids on two different keyed dungeons in the SAME tick, one key owned.
    write_command(str(wd), PID, "DUNGEON_RAID",
                  {"x": POI_A[0], "y": POI_A[1], "troops": {"militia": 10},
                   "choice": "hold", "from_village_id": vid},
                  client_request_id="raid_first")
    write_command(str(wd), PID, "DUNGEON_RAID",
                  {"x": POI_B[0], "y": POI_B[1], "troops": {"militia": 10},
                   "choice": "hold", "from_village_id": vid},
                  client_request_id="raid_second")
    _tick(wd)
    assert _keys(wd) == 0, "key must never go negative"
    runs = _runs(wd)
    assert len(runs) == 1, f"one key must open at most one dungeon, got {list(runs)}"
    run = next(iter(runs.values()))
    assert (int(run.get("x")), int(run.get("y"))) == POI_A
    rej = _rejection_events(wd)
    assert any(str(p.get("reason") or "") == "dungeon_key_required" for p in rej), \
        f"loser must get a clean key-required rejection, got {rej}"
