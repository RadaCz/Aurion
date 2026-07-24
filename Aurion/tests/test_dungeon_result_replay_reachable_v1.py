"""B1 (playtest 2026-07-24): a dungeon result — WIN and especially LOSS — must be REPLAYABLE like a
raid. A dungeon loss used to silently eat the key + army with no replay: the replay was written to
reports/replay_<id>.json, which the viewer route (GET /api/game/replay/<id> -> replays/<id>.json) never
serves, and the DUNGEON_RESULT feed item / reports_recent projection carried no replay linkage.

This drives a real dungeon loss (8 bare militia lose room 1 per the enemy-squad calibration) and asserts
the replay is reachable exactly as a raid's is: persisted at replays/battle_<event_id>.json and advertised
as replay_id on both the reports_recent dungeon item and the player_feed DUNGEON_RESULT item.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _find_tier1_dungeon(world_seed: str, workdir: str, radius: int = 15):
    from game.world.map_poi_resolver_v1 import PoiResolverContext
    from game.mvp.dungeon_raid import get_tile
    ctx = PoiResolverContext.from_workdir(workdir)
    for y in range(-radius, radius + 1):
        for x in range(-radius, radius + 1):
            tile = get_tile(x, y, world_seed, poi_context=ctx)
            poi = tile.get("poi") if isinstance(tile, dict) else None
            if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon" and int(poi.get("tier") or 1) == 1:
                return (x, y)
    return None


def test_dungeon_loss_replay_is_route_reachable_and_linked_v1(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=123, season_length_ticks=1000)
    (wd / "contract.json").write_text(json.dumps({"schema": "contract_v0", "world_seed": "123"}), encoding="utf-8")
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
                  payload={"nickname": "T", "village_name": "V", "x": 0, "y": 0}, client_request_id="reg")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vmap = vdoc.get("villages") or {}
    vid = next(k for k, v in vmap.items() if isinstance(v, dict) and str(v.get("owner_id") or "") == "player1")
    vmap[vid].setdefault("troops", {})["militia"] = 10
    (wd / "villages.json").write_text(json.dumps(vdoc), encoding="utf-8")

    coord = _find_tier1_dungeon("123", str(wd))
    assert coord, "no tier-1 dungeon POI within r=15 for seed 123"
    dx, dy = coord
    write_command(str(wd), player_id="player1", command_type="DUNGEON_RAID",
                  payload={"x": dx, "y": dy, "troops": {"militia": 8}, "choice": "hold", "tactic": "AGGRESSIVE_PUSH"},
                  client_request_id="raid1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # The dungeon report on disk (a LOSS: winner=defender).
    dungeon_reports = []
    for p in (wd / "reports").glob("battle_*.json"):
        d = json.loads(p.read_text(encoding="utf-8"))
        if str(d.get("kind") or "") == "dungeon" and str(d.get("attacker_id") or "") == "player1":
            dungeon_reports.append(d)
    assert dungeon_reports, "DUNGEON_RAID resolved but no kind=dungeon report on disk"
    rep = dungeon_reports[0]
    event_id = str(rep.get("event_id") or "")
    assert event_id, "dungeon report has no event_id"

    # B1 core: the replay must be persisted where the viewer route serves it (replays/battle_<id>.json),
    # NOT the old reports/replay_<id>.json which the route can never read.
    replay_file = wd / "replays" / f"battle_{event_id}.json"
    assert replay_file.is_file(), (
        f"dungeon replay not reachable by GET /api/game/replay/battle_{event_id}: "
        f"expected {replay_file} (raids write replays/battle_<id>.json). "
        f"replays dir: {[p.name for p in (wd / 'replays').glob('*.json')] if (wd / 'replays').exists() else 'MISSING'}"
    )

    from game.mvp.status_cli import read_status_summary
    status = read_status_summary(str(wd), "player1")

    rr_dungeon = [r for r in (status.get("reports_recent") or [])
                  if isinstance(r, dict) and str(r.get("kind") or "") == "dungeon"]
    assert rr_dungeon, "reports_recent has no dungeon item"
    assert str(rr_dungeon[0].get("replay_id") or "") == f"battle_{event_id}", (
        f"reports_recent dungeon item must advertise replay_id=battle_{event_id}; got {rr_dungeon[0].get('replay_id')!r}"
    )

    feed_dungeon = [i for i in (status.get("player_feed") or [])
                    if isinstance(i, dict) and str(i.get("kind") or "") == "DUNGEON_RESULT"]
    assert feed_dungeon, "player_feed has no DUNGEON_RESULT item"
    fi = feed_dungeon[0]
    assert str(fi.get("replay_id") or "") == f"battle_{event_id}", (
        f"DUNGEON_RESULT feed item must carry replay_id=battle_{event_id} so the client shows a watch-replay "
        f"button (win or loss); got {fi.get('replay_id')!r}"
    )
    assert str(fi.get("event_id") or "") == event_id, "DUNGEON_RESULT feed item must carry event_id"
