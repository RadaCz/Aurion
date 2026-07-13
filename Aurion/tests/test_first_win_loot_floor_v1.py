"""First-win loot floor (owner-approved 2026-07-13): a player's first-ever
raid win must yield a guaranteed minimum loot payout (120 per resource,
per FIRST_WIN_LOOT_FLOOR). Mints resources -> exactly-once semantics are
mandatory, covered here by explicit replay tests.

Scenarios:
- first win: floor applied on both BATTLE and RAID paths, resources
  actually credited to the attacker's village
- second win: no floor (only natural loot)
- loss: no floor
- NPC retaliation (attacker is NPC): no floor even on ATTACKER win
- idempotence: applying the SAME report twice does NOT double-credit
- natural loot already above floor: no topup, but the applied flag IS
  set (so a subsequent win doesn't retrigger)
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.first_win_loot_floor_v1 import (
    FIRST_WIN_LOOT_FLOOR,
    apply_first_win_loot_floor_from_raid_report,
    apply_first_win_loot_floor_if_needed,
)

pytestmark = [pytest.mark.product]


def _mk_workdir(tmp_path: Path, pid: str = "p1") -> tuple[Path, str]:
    """Set up a workdir with one owned village for pid at v_001, resources 0."""
    wd = tmp_path / "wd"
    wd.mkdir()
    vdoc = {
        "schema": "villages_v0",
        "villages": {
            "v_001": {
                "owner_id": pid,
                "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
                "buildings": {},
                "troops": {},
                "x": 0,
                "y": 0,
            },
        },
    }
    (wd / "villages.json").write_text(json.dumps(vdoc, sort_keys=True) + "\n", encoding="utf-8")
    return wd, "v_001"


def _battle_rep(**over) -> dict:
    base = {
        "schema": "battle_report_v1",
        "winner": "ATTACKER",
        "attacker_id": "p1",
        "from": "v_001",
        "to": "npc_village_0",
        "event_id": "e_1",
        "tick": 10,
        "loot": {"wood": 2, "clay": 1, "iron": 1, "food": 0},
    }
    base.update(over)
    return base


def _read_village_resources(wd: Path, vid: str = "v_001") -> dict:
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    return dict(vdoc["villages"][vid]["resources"])


def _read_first_win_flag(wd: Path, pid: str) -> dict | None:
    p = wd / "player_stats.json"
    if not p.exists():
        return None
    stats = json.loads(p.read_text(encoding="utf-8"))
    rec = (stats.get("players") or {}).get(pid) or {}
    return rec.get("first_win_bounty")


def test_first_win_applies_floor_and_credits_village(tmp_path: Path) -> None:
    wd, vid = _mk_workdir(tmp_path)
    rep = _battle_rep()
    out = apply_first_win_loot_floor_if_needed(str(wd), rep)

    # Report loot now honestly reads the floored total.
    assert out["loot"] == {"wood": FIRST_WIN_LOOT_FLOOR, "clay": FIRST_WIN_LOOT_FLOOR,
                           "iron": FIRST_WIN_LOOT_FLOOR, "food": FIRST_WIN_LOOT_FLOOR}
    # Marker on the report so the UI can surface the bounty.
    assert out["first_win_bounty"]["floor"] == FIRST_WIN_LOOT_FLOOR
    assert out["first_win_bounty"]["topup"]["wood"] == FIRST_WIN_LOOT_FLOOR - 2
    # Resources actually credited to the attacker's village on disk.
    res = _read_village_resources(wd)
    assert res["wood"] == FIRST_WIN_LOOT_FLOOR - 2
    assert res["clay"] == FIRST_WIN_LOOT_FLOOR - 1
    assert res["iron"] == FIRST_WIN_LOOT_FLOOR - 1
    assert res["food"] == FIRST_WIN_LOOT_FLOOR - 0
    # Applied flag persisted so a later win won't re-trigger.
    flag = _read_first_win_flag(wd, "p1")
    assert flag and flag["applied_event_id"] == "e_1"


def test_second_win_gets_no_floor(tmp_path: Path) -> None:
    wd, vid = _mk_workdir(tmp_path)
    apply_first_win_loot_floor_if_needed(str(wd), _battle_rep())
    res_after_first = _read_village_resources(wd)
    # Second, DIFFERENT win: same player, different event_id, real ATTACKER win.
    second = _battle_rep(event_id="e_2", tick=20, loot={"wood": 3, "clay": 2, "iron": 1, "food": 1})
    out = apply_first_win_loot_floor_if_needed(str(wd), second)
    # Report loot untouched; no bounty marker.
    assert out["loot"] == {"wood": 3, "clay": 2, "iron": 1, "food": 1}
    assert "first_win_bounty" not in out
    # No additional resources credited beyond what the first win landed.
    res_after_second = _read_village_resources(wd)
    assert res_after_first == res_after_second


def test_loss_does_not_apply_floor(tmp_path: Path) -> None:
    wd, vid = _mk_workdir(tmp_path)
    rep = _battle_rep(winner="DEFENDER")
    out = apply_first_win_loot_floor_if_needed(str(wd), rep)
    assert "first_win_bounty" not in out
    assert _read_village_resources(wd) == {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    assert _read_first_win_flag(wd, "p1") is None


def test_npc_retaliation_attacker_does_not_apply_floor(tmp_path: Path) -> None:
    """A real player defending against NPC retaliation MUST NOT see the
    first-win bounty. attacker_id starts with "npc" -> skip entirely."""
    wd, vid = _mk_workdir(tmp_path)
    rep = _battle_rep(attacker_id="npc_0", from_="npc_village_0", to="v_001")
    # Kwargs don't allow "from" (Python reserved). Set it explicitly.
    rep["from"] = "npc_village_0"
    rep["to"] = "v_001"
    out = apply_first_win_loot_floor_if_needed(str(wd), rep)
    assert "first_win_bounty" not in out
    assert _read_village_resources(wd) == {"wood": 0, "clay": 0, "iron": 0, "food": 0}


def test_idempotent_replay_of_same_event_does_not_double_credit(tmp_path: Path) -> None:
    """CRITICAL exactly-once test: applying the SAME report twice must
    NOT double-credit resources."""
    wd, vid = _mk_workdir(tmp_path)
    rep1 = _battle_rep()
    apply_first_win_loot_floor_if_needed(str(wd), rep1)
    res_first = _read_village_resources(wd)

    # Same event_id, same attacker, same report -- replay.
    rep2 = _battle_rep()
    out2 = apply_first_win_loot_floor_if_needed(str(wd), rep2)
    res_after_replay = _read_village_resources(wd)

    assert res_first == res_after_replay, (
        f"replay double-credited: {res_first} -> {res_after_replay}"
    )
    # Same-event replay still reflects the topup on the report itself so
    # the feed reads the honest floored total on both reads.
    assert out2["first_win_bounty"]["floor"] == FIRST_WIN_LOOT_FLOOR
    assert out2["loot"]["wood"] == FIRST_WIN_LOOT_FLOOR


def test_natural_loot_above_floor_marks_applied_but_no_topup(tmp_path: Path) -> None:
    """When the very first win happens to already loot >= floor of every
    resource, no topup is credited, BUT the applied flag IS set so a
    later win doesn't retrigger the floor either."""
    wd, vid = _mk_workdir(tmp_path)
    fat_loot = {"wood": 500, "clay": 500, "iron": 500, "food": 500}
    rep = _battle_rep(loot=fat_loot)
    out = apply_first_win_loot_floor_if_needed(str(wd), rep)
    assert out["first_win_bounty"] == {"topup": {}, "floor": FIRST_WIN_LOOT_FLOOR}
    # Village resources NOT topped up (natural loot was already applied
    # elsewhere; this module doesn't touch that -- it only fills the gap).
    assert _read_village_resources(wd) == {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    # Applied flag IS set so subsequent wins don't retrigger.
    assert _read_first_win_flag(wd, "p1") is not None
    # Second win: no bounty marker even though village has 0 resources.
    out2 = apply_first_win_loot_floor_if_needed(str(wd), _battle_rep(event_id="e_2"))
    assert "first_win_bounty" not in out2


def test_raid_report_path_applies_floor(tmp_path: Path) -> None:
    """RAID_RESOLVE path (raid_report_v0) also grants the floor via its
    dedicated shim -- symmetric with raid_win_hero_xp_v1's dual-wiring."""
    wd, vid = _mk_workdir(tmp_path)
    raid_rep = {
        "schema": "raid_report_v0",
        "success": True,
        "attacker_id": "p1",
        "attacker_village_id": "v_001",
        "defender_village_id": "npc_village_0",
        "event_id": "raid_e_1",
        "tick": 10,
        "loot": {"wood": 2, "clay": 1, "iron": 1, "food": 0},
    }
    out = apply_first_win_loot_floor_from_raid_report(str(wd), raid_rep)
    assert out["first_win_bounty"]["floor"] == FIRST_WIN_LOOT_FLOOR
    assert out["loot"] == {"wood": FIRST_WIN_LOOT_FLOOR, "clay": FIRST_WIN_LOOT_FLOOR,
                           "iron": FIRST_WIN_LOOT_FLOOR, "food": FIRST_WIN_LOOT_FLOOR}
    res = _read_village_resources(wd)
    assert res["wood"] == FIRST_WIN_LOOT_FLOOR - 2


def test_battle_and_raid_paths_share_applied_flag(tmp_path: Path) -> None:
    """The same player's first BATTLE win must exhaust the flag for the
    RAID path too (and vice versa) -- one first-ever win per player,
    regardless of which code path resolved it."""
    wd, vid = _mk_workdir(tmp_path)
    # First: BATTLE path applies the floor.
    apply_first_win_loot_floor_if_needed(str(wd), _battle_rep())
    res_after_battle = _read_village_resources(wd)
    # Second: RAID path (different event_id) must NOT re-apply the floor.
    raid_rep = {
        "schema": "raid_report_v0",
        "success": True,
        "attacker_id": "p1",
        "attacker_village_id": "v_001",
        "defender_village_id": "npc_village_0",
        "event_id": "raid_e_1",
        "tick": 20,
        "loot": {"wood": 2, "clay": 1, "iron": 1, "food": 0},
    }
    out = apply_first_win_loot_floor_from_raid_report(str(wd), raid_rep)
    assert "first_win_bounty" not in out
    assert res_after_battle == _read_village_resources(wd)


def test_reports_recent_meta_forwards_first_win_bounty_and_hero_xp(tmp_path: Path) -> None:
    """status_cli's reports_recent projection must copy the raid-win markers
    (first_win_bounty AND hero_xp_gain) from the disk battle report to the
    meta dict the feed consumes. Without this the "🎁 First raid bounty"
    chip line and "+5 commander XP" text NEVER reach the UI, even though
    the disk report has both."""
    from game.client_writer import write_command
    from game.mvp.status_cli import read_status_summary
    from game.mvp.tick_runner import init_workdir, run_tick

    wd = tmp_path / "wd_feed"
    init_workdir(str(wd), seed=1, season_length_ticks=200)
    contract = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"

    write_command(str(wd), "p1", "REGISTER",
                  {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
                  client_request_id="r1")
    run_tick(str(wd), contract_path=str(contract))

    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v1 = next(vid for vid, v in vdoc["villages"].items() if v.get("owner_id") == "p1")
    npc_vid = next(vid for vid, v in vdoc["villages"].items() if str(v.get("owner_id") or "").startswith("npc_"))
    vdoc["villages"][v1]["troops"] = {"militia": 500, "archer": 0, "scout": 0}
    vdoc["villages"][v1]["resources"] = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    vdoc["villages"][npc_vid]["troops"] = {"militia": 1, "archer": 0}
    vdoc["villages"][npc_vid]["resources"] = {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000}
    (wd / "villages.json").write_text(json.dumps(vdoc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    write_command(str(wd), "p1", "ATTACK",
                  {"from_village_id": v1, "to_village_id": npc_vid, "troops": {"militia": 500},
                   "tactic": "AGGRESSIVE_PUSH"},
                  client_request_id="atk_1")
    for _ in range(30):
        run_tick(str(wd), contract_path=str(contract))
        if list((wd / "reports").glob("battle_*.json")):
            break
    status = read_status_summary(str(wd), "p1")
    battles = [r for r in (status.get("reports_recent") or [])
               if str(r.get("kind") or "") == "battle" and str(r.get("attacker_id") or "") == "p1"]
    assert battles, "no p1 battle in reports_recent"
    b = battles[0]
    assert isinstance(b.get("first_win_bounty"), dict), (
        f"reports_recent meta must forward first_win_bounty from the disk report; "
        f"got {b.get('first_win_bounty')!r}"
    )
    assert b["first_win_bounty"].get("floor") == FIRST_WIN_LOOT_FLOOR
    assert int(b.get("hero_xp_gain") or 0) == 5, (
        f"reports_recent meta must forward hero_xp_gain; got {b.get('hero_xp_gain')!r}"
    )


def test_end_to_end_battle_grants_floor_via_tick_runner(tmp_path: Path) -> None:
    """Live integration: a real player-initiated ATTACK win through the
    full tick_runner path must yield a raid report with the floor applied
    (proves the dispatch hook is wired in _resolve_battle)."""
    from game.client_writer import write_command
    from game.mvp.tick_runner import init_workdir, run_tick

    wd = tmp_path / "wd_live"
    init_workdir(str(wd), seed=1, season_length_ticks=200)
    contract = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"

    write_command(str(wd), "p1", "REGISTER",
                  {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
                  client_request_id="r1")
    run_tick(str(wd), contract_path=str(contract))

    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v1 = next(vid for vid, v in vdoc["villages"].items() if v.get("owner_id") == "p1")
    npc_vid = next(vid for vid, v in vdoc["villages"].items() if str(v.get("owner_id") or "").startswith("npc_"))
    vdoc["villages"][v1]["troops"] = {"militia": 500, "archer": 0, "scout": 0}
    vdoc["villages"][v1]["resources"] = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    vdoc["villages"][npc_vid]["troops"] = {"militia": 1, "archer": 0}
    vdoc["villages"][npc_vid]["resources"] = {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000}
    (wd / "villages.json").write_text(json.dumps(vdoc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    write_command(str(wd), "p1", "ATTACK",
                  {"from_village_id": v1, "to_village_id": npc_vid, "troops": {"militia": 500},
                   "tactic": "AGGRESSIVE_PUSH"},
                  client_request_id="atk_1")
    for _ in range(30):
        run_tick(str(wd), contract_path=str(contract))
        if list((wd / "reports").glob("battle_*.json")):
            break
    battles = [json.loads(p.read_text(encoding="utf-8")) for p in (wd / "reports").glob("battle_*.json")]
    battles = [b for b in battles if str(b.get("attacker_id") or "") == "p1"]
    assert battles, "no p1 battle report"
    b = battles[0]
    assert str(b.get("winner") or "") == "ATTACKER"
    assert "first_win_bounty" in b, "tick_runner._resolve_battle did not wire the loot-floor grant"
    assert b["first_win_bounty"]["floor"] == FIRST_WIN_LOOT_FLOOR
    # Player village must actually have >= floor of each resource.
    vdoc2 = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    res = vdoc2["villages"][v1]["resources"]
    for k in ("wood", "clay", "iron", "food"):
        assert int(res[k]) >= FIRST_WIN_LOOT_FLOOR, (
            f"resource {k} = {res[k]} < floor {FIRST_WIN_LOOT_FLOOR}"
        )
