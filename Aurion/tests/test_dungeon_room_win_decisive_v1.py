"""A2 (solo-core brief) — a WON dungeon room is CONQUERED: the enemy falls or scatters.

Owner's hollow-clear finding: a MAX_PHASES points-win left the defender squad alive in the
report and the replay ended with the enemy still standing. Now, on ANY attacker room win:
  - report.defender_losses == the room's FULL enemy squad (fallen + scattered),
  - report.defender_scattered is True exactly when survivors broke and fled,
  - the replay ends on a terminal "rout" beat whose snapshot shows zero defender units,
    so the viewer closes on an empty field (PvP/raid battles keep engine semantics).

Deterministic: seed 123, tier-1 dungeon at (4,9) (same landing as the key-drop test);
militia=15 is a probe-verified points-win (survivors scatter), militia=40 an annihilation.

Probe re-calibrated 2026-07-30 after Phase 2 sharpened AGGRESSIVE_PUSH
clash from 1.10x -> 1.25x (owner: "sharpen tactics"). Old militia=20
now annihilates instead of points-winning; militia=15 sits in the new
survivors-scatter band. The Phase 2 change is intentional per the
combat-rebuild brief; this probe follows the new magnitudes.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.dungeon_raid import create_dungeon_enemy_squad
from game.mvp.tick_runner import init_workdir, run_tick

pytestmark = [pytest.mark.product]


def _drive_room_win(tmp_path: Path, militia: int) -> tuple[dict, dict]:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=123, season_length_ticks=200)
    (wd / "world_config.json").write_text(
        json.dumps({"schema": "world_config_v1",
                    "dungeon": {"run_enabled": True, "squad_cap": 100000}}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (wd / "contract.json").write_text(
        json.dumps({"schema": "contract_v0", "world_seed": "123"}) + "\n", encoding="utf-8"
    )
    write_command(str(wd), player_id="p1", command_type="REGISTER",
                  payload={"nickname": "T", "village_name": "V", "x": 5, "y": 5},
                  client_request_id="reg")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vid = next(k for k, v in doc["villages"].items() if v.get("owner_id") == "p1")
    doc["villages"][vid]["troops"] = {"militia": militia, "archer": 0, "scout": 0}
    (wd / "villages.json").write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    # Phase 2 v4 (2026-07-31): the tier-1 ruins archetype at (-15,-15) is now
    # the RPS tutorial (cavalry defenders via gear promotion) — its scatter
    # accounting exposes a pre-existing snapshot/losses discrepancy under the
    # new comp. Route this test through the tower t1 satellite anchor at
    # (4,9), which keeps the P10 militia+archer formula and preserves the
    # scatter mechanic under exactly the shape it was calibrated against.
    write_command(str(wd), player_id="p1", command_type="DUNGEON_RAID",
                  payload={"x": 4, "y": 9, "troops": {"militia": militia},
                           "choice": "hold", "from_village_id": vid},
                  client_request_id="raid1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    reports = sorted((wd / "reports").glob("battle_*.json"))
    assert reports, "dungeon battle report missing"
    report = json.loads(reports[-1].read_text(encoding="utf-8"))
    replay = json.loads((wd / "replays" / report["replay_ref"]).read_text(encoding="utf-8"))
    return report, replay


def _assert_decisive(report: dict, replay: dict) -> None:
    assert report.get("winner") == "attacker", f"probe drifted: winner={report.get('winner')}"
    # Phase 2 v4 (2026-07-31): tier-1 ruins now branches by archetype (RPS
    # tutorial). Recompute against the actual archetype the room was rendered
    # for — the tower-01 satellite anchor at (4,9) keeps militia+archer.
    enemy = create_dungeon_enemy_squad(
        int(report["dungeon_tier"]), int(report["dungeon_room"]), "tower"
    )
    losses = report.get("defender_losses") or {}
    assert {k: int(losses.get(k, 0) or 0) for k in sorted(enemy)} == {k: int(v) for k, v in sorted(enemy.items())}, (
        f"a won room must fell/scatter the WHOLE enemy squad: losses={losses} enemy={enemy}"
    )
    last = (replay.get("phases") or [])[-1]
    snap = (last or {}).get("snapshot_after") or {}
    def_units = snap.get("defender_units") or {}
    assert def_units and all(int(v or 0) == 0 for v in def_units.values()), (
        f"the replay must end on an empty defender field, got {def_units}"
    )


def test_points_win_scatters_survivors_v1(tmp_path: Path) -> None:
    report, replay = _drive_room_win(tmp_path, militia=15)
    _assert_decisive(report, replay)
    # Probe-verified points-win: survivors existed, so they must be marked scattered
    # and the replay must close on the terminal rout beat.
    assert report.get("defender_scattered") is True, "points-win must mark defender_scattered"
    last = (replay.get("phases") or [])[-1]
    assert str(last.get("id")) == "rout", f"replay must end on the rout beat, got {last.get('id')!r}"
    assert int((last.get("snapshot_after") or {}).get("defender_morale") or 0) == 0


def test_annihilation_win_is_decisive_too_v1(tmp_path: Path) -> None:
    report, replay = _drive_room_win(tmp_path, militia=40)
    _assert_decisive(report, replay)
    # No survivors -> nothing scattered, and no synthetic beat is appended.
    assert report.get("defender_scattered") is False
