"""CONTRACT art. 7 — the dungeon squad cap is config, and both entry paths agree.

P3 + the cap half of P1 (PROGRESSION_INTEGRITY.md):

- The cap of 8 was a bare literal in the monolith (`tick_runner.py`, "P50.5") with no
  stated rationale and no way to tune it. Owner decision 2026-07-20: the cap STAYS at 8
  (a dungeon is a small elite party, not a mass raid) — but it must live in world_config
  so it is a knob, not a magic number.
- P3: the two entry paths counted units differently. `DUNGEON_ENTER` summed only
  `militia` + `archer`; `DUNGEON_RAID` accepts arbitrary unit keys. So geared/role units
  (e.g. `spear_t1`, which real runs DO field — measured: a cleared room 1 returns
  `survivors {militia 4, spear_t1 8}`) were uncapped on one path and invisible to the
  other's accounting. Two doors into one system with different rules is how a cap gets
  bypassed by accident.

Pin: the cap comes from config, defaults to 8, and counts every unit in the squad.
"""

from __future__ import annotations

import json
import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
CONTRACT = str(REPO / "game" / "contracts" / "game_contract_v0.json")


def test_squad_cap_is_declared_in_world_config_v1() -> None:
    """The number must be a knob, not a literal buried in the monolith."""
    from game.mvp.world_config import DEFAULTS

    dungeon = (DEFAULTS.get("dungeon") or {}) if isinstance(DEFAULTS, dict) else {}
    assert "squad_cap" in dungeon, (
        "world_config has no dungeon.squad_cap — the cap is still a bare literal in "
        "tick_runner, so it cannot be tuned per world profile."
    )
    assert int(dungeon["squad_cap"]) == 8, (
        f"the owner-decided cap is 8 (small elite party); config says {dungeon['squad_cap']}"
    )


def _reject_reason(wd: str, squad: dict) -> str:
    """Send DUNGEON_ENTER with `squad`; return the rejection code from THIS tick only.

    Scanning the whole log and taking the last match silently returns the PREVIOUS
    command's rejection when the current one is accepted — which made this test pass
    while proving nothing. Snapshot the log first and read only what this tick appended.
    """
    from game.client_writer import write_command
    from game.mvp.tick_runner import run_tick

    log = pathlib.Path(wd) / "events.jsonl"
    before = len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0
    write_command(wd, "p1", "DUNGEON_ENTER",
                  {"hero_id": "hero_p1", "x": 6, "y": 0, "village_id": "v_001",
                   "squad": squad}, f"d_{'_'.join(f'{k}{v}' for k, v in sorted(squad.items()))}")
    run_tick(wd, contract_path=CONTRACT)
    fresh = log.read_text(encoding="utf-8").splitlines()[before:]
    for line in fresh:
        if "DUNGEON_REJECTED" in line:
            return str((json.loads(line).get("payload") or {}).get("code") or "")
    return ""


@pytest.mark.slow_io
def test_cap_counts_every_unit_not_just_militia_and_archer_v1(tmp_path) -> None:
    """P3: a squad of role units must hit the same cap as a squad of militia."""
    from game.client_writer import write_command
    from game.mvp.tick_runner import init_workdir, run_tick

    wd = str(tmp_path)
    init_workdir(wd, seed=1, season_length_ticks=1000)
    write_command(wd, "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    run_tick(wd, contract_path=CONTRACT)

    cfg_path = tmp_path / "world_config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg.setdefault("dungeon", {})["run_enabled"] = True
    cfg_path.write_text(json.dumps(cfg, sort_keys=True) + "\n", encoding="utf-8")

    vpath = tmp_path / "villages.json"
    vdoc = json.loads(vpath.read_text(encoding="utf-8"))
    vid = next(k for k, v in (vdoc.get("villages") or {}).items()
               if str(v.get("owner_id") or "") == "p1")
    vdoc["villages"][vid]["troops"] = {"militia": 40, "archer": 20, "spear_t1": 20}
    vpath.write_text(json.dumps(vdoc, sort_keys=True) + "\n", encoding="utf-8")
    write_command(wd, "p1", "HERO_CREATE", {}, "h1")
    run_tick(wd, contract_path=CONTRACT)

    # Control: militia+archer over the cap is rejected today.
    assert _reject_reason(wd, {"militia": 7, "archer": 3}) == "squad_too_large", (
        "premise broken — the militia/archer cap no longer rejects an oversized squad"
    )
    # P3: the same total made of role units must be rejected too.
    assert _reject_reason(wd, {"militia": 2, "spear_t1": 8}) == "squad_too_large", (
        "CONTRACT FAIL: 10 units slipped past the cap because they were not militia or "
        "archer. DUNGEON_ENTER counts only militia+archer while DUNGEON_RAID accepts any "
        "unit key, so role units — which real runs field — bypass the cap entirely."
    )
