"""CONTRACT art. 7 — a resolved dungeon raid must PROJECT into the player's
status (reports_recent kind="dungeon" + player_feed DUNGEON_RESULT).

Root cause (contract audit finding 2, second layer — reproduced on the real
:8080 stack): the WRITE side has always been correct — dungeon_raid.py writes
`reports/battle_<id>.json` with schema "report_v0" and kind "dungeon", and
troop losses persist. The READ side dropped it:

  * status_cli.read_status_summary projects report schemas to feed kinds by
    SCHEMA NAME ONLY — battle_report_v1→"battle", dungeon_report_v0→"dungeon"
    — so a dungeon raid report (schema report_v0) fell to kind="other".
  * player_feed_v1.build_player_feed line ~381 skips every reports_recent
    entry whose kind is not in ("battle", "dungeon").

Result: squad+key consumed, battle resolved, report on disk — and the player
sees NOTHING (no DUNGEON_RESULT in feed, Reports dungeon filter empty). The
old `test_dungeon_raid_produces_report` couldn't catch it: its assertions are
conditional (`if reports_dir.exists(): if report_files:`).

This test drives the ENGINE end-to-end (write_command → run_tick →
read_status_summary) with HARD assertions on the projection.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _find_dungeon_tile(world_seed: str, workdir: str, radius: int = 15) -> tuple[int, int] | None:
    from game.world.map_poi_resolver_v1 import PoiResolverContext
    from game.mvp.dungeon_raid import get_tile

    ctx = PoiResolverContext.from_workdir(workdir)
    for y in range(-radius, radius + 1):
        for x in range(-radius, radius + 1):
            tile = get_tile(x, y, world_seed, poi_context=ctx)
            poi = tile.get("poi") if isinstance(tile, dict) else None
            if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon" \
                    and int(poi.get("tier") or 1) == 1:
                return (x, y)
    return None


def test_art7_dungeon_raid_report_projects_to_feed_v1(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=123, season_length_ticks=1000)
    (wd / "contract.json").write_text(
        json.dumps({"schema": "contract_v0", "world_seed": "123"}), encoding="utf-8")

    # Enable dungeon runs (default False; launcher + serve stacks enable it).
    cfg_path = wd / "world_config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    if not isinstance(cfg, dict):
        cfg = {}
    cfg.setdefault("schema", "world_config_v1")
    dcfg = cfg.get("dungeon") if isinstance(cfg.get("dungeon"), dict) else {}
    dcfg["run_enabled"] = True
    cfg["dungeon"] = dcfg
    cfg_path.write_text(json.dumps(cfg, sort_keys=True), encoding="utf-8")

    write_command(str(wd), player_id="player1", command_type="REGISTER",
                  payload={"nickname": "T", "village_name": "V", "x": 0, "y": 0},
                  client_request_id="reg")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Give the village a squad directly (engine-level test; the HTTP path is
    # covered by test_contract_art7_dungeon_run_returns_result_v1).
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vmap = vdoc.get("villages") or {}
    vid = next((k for k, v in vmap.items()
                if isinstance(v, dict) and str(v.get("owner_id") or "") == "player1"), None)
    assert vid, "art7 pre: player1 has no village"
    vmap[vid].setdefault("troops", {})["militia"] = 10
    (wd / "villages.json").write_text(json.dumps(vdoc), encoding="utf-8")

    coord = _find_dungeon_tile("123", str(wd))
    assert coord, "art7 pre: no tier-1 dungeon POI within r=15 for seed 123"
    dx, dy = coord

    write_command(str(wd), player_id="player1", command_type="DUNGEON_RAID",
                  payload={"x": dx, "y": dy, "troops": {"militia": 8},
                           "choice": "hold", "tactic": "AGGRESSIVE_PUSH"},
                  client_request_id="raid1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Truth on disk: the raid resolved and wrote a dungeon report.
    reports = list((wd / "reports").glob("battle_*.json"))
    dungeon_reports = []
    for p in reports:
        d = json.loads(p.read_text(encoding="utf-8"))
        if str(d.get("kind") or "") == "dungeon" and str(d.get("attacker_id") or "") == "player1":
            dungeon_reports.append(d)
    assert dungeon_reports, (
        "art7 FAIL(write): DUNGEON_RAID resolved but no kind=dungeon report on disk "
        f"(reports={[p.name for p in reports]!r})"
    )

    # Projection: status must expose it (this is what the UI reads).
    from game.mvp.status_cli import read_status_summary
    status = read_status_summary(str(wd), "player1")

    rr = status.get("reports_recent") or []
    rr_dungeon = [r for r in rr if isinstance(r, dict)
                  and str(r.get("kind") or "") == "dungeon"]
    assert rr_dungeon, (
        "CONTRACT art.7 FAIL: dungeon raid report exists on disk but "
        "reports_recent projects it with kind="
        f"{[str(r.get('kind')) for r in rr if isinstance(r, dict)]!r} — the "
        "schema-name-only mapping drops schema=report_v0 dungeon reports."
    )

    feed = status.get("player_feed") or []
    feed_dungeon = [i for i in feed if isinstance(i, dict)
                    and str(i.get("kind") or "") == "DUNGEON_RESULT"]
    assert feed_dungeon, (
        "CONTRACT art.7 FAIL: no DUNGEON_RESULT in player_feed after a resolved "
        "dungeon raid — squad losses applied but the player sees NOTHING "
        f"(feed kinds={[str(i.get('kind')) for i in feed[:10] if isinstance(i, dict)]!r})."
    )
