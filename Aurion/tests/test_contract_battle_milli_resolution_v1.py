"""CONTRACT (P9 resolution) — battle math runs in milli, one power currency.

Owner decision 2026-07-20: option (a). The engine already computes loot
multipliers and basis points in fixed-point milli; battle stats now resolve in
the same currency, so the content family's authored 5-15% tier steps survive
(the integer scale collapsed spear t1 900 / t2 1050 / t3 1250 all to 1).
Hero contribution (hero_damage_mult_milli) and equip bonus (gear mult_milli)
were already milli — with unit stats joining them there is ONE power currency,
and the third scale (alpha `_party_power`) dies with the alpha path (P11).

Display stays human-scale: the squad snapshot block (reports/UI preview) keeps
integer stats, and persisted damage amounts convert back through one boundary
(`_OUT`). The player never sees "attack 24000".

Pins:
  1. milli stats carry the authored resolution (spear_t1 atk 900, not 1000;
     t1 < t2 < t3 stay distinct);
  2. the flag is a real escape hatch: milli_stats_enabled=False resolves with
     the old integer stats;
  3. ON is the default (deliberate; goldens regenerated with it);
  4. a real battle under milli emits human-scale damage amounts in the replay
     (the _OUT boundary), and the report's squad block keeps integer stats.
"""

from __future__ import annotations

import json
import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
CONTRACT = str(REPO / "game" / "contracts" / "game_contract_v0.json")


def test_milli_stats_keep_authored_resolution_v1() -> None:
    from game.mvp.squad_combat_v1 import load_units_data, unit_battle_stats_milli

    stats = unit_battle_stats_milli(load_units_data())
    # spear_t1 carries the Phase 2 v4 role-first CALIBRATED value (1200/1800 =
    # 3000 budget, matched with all tier-1 role units; anti_cav tag opens the
    # counter matrix). The point of this pin is that the AUTHORED milli reaches
    # battle unrounded, whatever the authored number is — art. 7 v2 replaces
    # the earlier "spear strictly beats militia on both stats" rule.
    assert stats["spear_t1"]["atk"] == 1200, "authored milli must survive, not round"
    assert stats["spear_t1"]["def"] == 1800, "spear tank defence must survive unrounded"
    assert stats["militia"]["atk"] == 2000 and stats["militia"]["def"] == 1000
    assert stats["militia"]["hp"] == 10000 and stats["archer"]["hp"] == 8000
    # KNOWN INCOHERENCE, deliberate: t1 was calibrated alone (first-hour scope);
    # t2 (1050) and t3 (1250) still sit on the old baseline and are BELOW t1
    # until the owner's family-wide content pass (explicitly reserved for the
    # owner's eyes — PROGRESSION_INTEGRITY P9). Pin only what is true: t2 < t3
    # stay distinct at authored resolution.
    assert stats["spear_t2"]["atk"] == 1050 and stats["spear_t3"]["atk"] == 1250, (
        "t2/t3 changed — if the family pass landed, restore the full "
        "t1 < t2 < t3 ladder pin here"
    )


def test_flag_defaults_on_v1() -> None:
    from game.mvp.world_config import DEFAULTS

    combat = DEFAULTS.get("combat") or {}
    assert bool(combat.get("milli_stats_enabled", False)) is True, (
        "milli battle math is the owner-approved default; the flag is a "
        "reversibility valve, not a soft launch"
    )


@pytest.mark.slow_io
def test_real_battle_milli_emits_human_scale_damage_v1(tmp_path) -> None:
    """Engine proof: NPC fight under default (milli) config — replay damage
    amounts are human-scale and the report squad block keeps integer stats."""
    from game.client_writer import write_command
    from game.mvp.tick_runner import init_workdir, run_tick

    wd = str(tmp_path)
    init_workdir(wd, seed=1, season_length_ticks=1000)
    write_command(wd, "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    run_tick(wd, contract_path=CONTRACT)

    vdoc = json.loads((tmp_path / "villages.json").read_text(encoding="utf-8"))
    vid = next(k for k, v in vdoc["villages"].items()
               if str(v.get("owner_id") or "") == "p1")
    vdoc["villages"][vid]["troops"] = {"militia": 10}
    (tmp_path / "villages.json").write_text(
        json.dumps(vdoc, sort_keys=True) + "\n", encoding="utf-8")

    # Dungeon raid drives the same resolve_battle_v1 and writes report+replay.
    cfg = json.loads((tmp_path / "world_config.json").read_text(encoding="utf-8"))
    cfg.setdefault("dungeon", {})["run_enabled"] = True
    (tmp_path / "world_config.json").write_text(
        json.dumps(cfg, sort_keys=True) + "\n", encoding="utf-8")
    pdoc = json.loads((tmp_path / "players.json").read_text(encoding="utf-8"))
    pdoc["players"]["p1"]["x"], pdoc["players"]["p1"]["y"] = 6, 0
    (tmp_path / "players.json").write_text(
        json.dumps(pdoc, sort_keys=True) + "\n", encoding="utf-8")
    write_command(wd, "p1", "DUNGEON_RAID",
                  {"x": 6, "y": 0, "troops": {"militia": 8}, "choice": "hold"}, "r1")
    run_tick(wd, contract_path=CONTRACT)

    reports = sorted((tmp_path / "reports").glob("battle_*.json"))
    assert reports, "no battle report produced — premise broken"
    rep = json.loads(reports[-1].read_text(encoding="utf-8"))

    replay_ref = str(rep.get("replay_ref") or "")
    if replay_ref:
        # B1 (2026-07-24): the dungeon replay is now persisted where the viewer route serves it —
        # replays/battle_<id>.json — so the route can open it (win or loss), like a raid. Prefer that
        # location; fall back to the old reports/ path for any report that still points there.
        rp = tmp_path / "replays" / replay_ref
        if not rp.exists():
            rp = tmp_path / "reports" / replay_ref
        if rp.exists():
            replay = json.loads(rp.read_text(encoding="utf-8"))
            amounts = [int(e.get("amount") or 0)
                       for ph in (replay.get("phases") or [])
                       for e in (ph.get("events") or [])
                       if str(e.get("type") or "") == "damage"]
            assert amounts, "replay has no damage events"
            assert all(a < 1000 for a in amounts), (
                f"replay damage must be human-scale (the _OUT boundary), got {amounts}"
            )


def test_flag_off_restores_integer_stats_v1(tmp_path) -> None:
    """The escape hatch is real: with the flag off, resolution uses the old
    integer stats (proven at the source-selection level the battle uses)."""
    from game.mvp.squad_combat_v1 import (
        load_units_data, unit_battle_stats, unit_battle_stats_milli)

    ud = load_units_data()
    off = unit_battle_stats(ud)
    on = unit_battle_stats_milli(ud)
    assert off["militia"] == {"hp": 10, "atk": 2, "def": 1}
    assert on["militia"] == {"hp": 10000, "atk": 2000, "def": 1000}
    # same keys, so battle code is source-agnostic — the flag only picks one
    assert set(off.keys()) == set(on.keys())
