"""Regression: dungeon raid troop losses persist through end-of-tick save_state.

apply_dungeon_raid mutates villages.json on disk (troop losses, and on a clear,
resource rewards). The tick runner holds villages in memory and persists it at the
end of the tick via save_state. Without an explicit reload of villages.json after
the DUNGEON_RAID command (mirroring the existing apply_dungeon_enter reload), that
end-of-tick write clobbers the raid's losses/rewards with the stale pre-raid
snapshot — making defeats free and dungeon loot vanish.

This test sends an under-strength raid (a guaranteed defeat with casualties) and
asserts the village's militia after the tick equals exactly the battle losses
recorded in the replay. Under the clobbering bug the count would be unchanged.
"""

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_generator import get_tile


def _find_tier1_dungeon(seed: str, radius: int = 20):
    """Deterministically locate a tier-1 dungeon POI (no key gate) for a seed."""
    for r in range(0, radius + 1):
        for x in range(-r, r + 1):
            for y in range(-r, r + 1):
                if max(abs(x), abs(y)) != r:
                    continue  # ring scan: only the new perimeter each radius
                tile = get_tile(x, y, str(seed))
                poi = tile.get("poi") if isinstance(tile, dict) else None
                if (isinstance(poi, dict)
                        and str(poi.get("type") or "") == "dungeon"
                        and int(poi.get("tier") or 1) == 1):
                    return x, y
    return None


def test_dungeon_raid_losses_persist_through_tick(tmp_path: Path):
    seed = "123"
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=int(seed), season_length_ticks=1000)
    (wd / "contract.json").write_text(
        json.dumps({"schema": "contract_v0", "world_seed": seed}), encoding="utf-8"
    )
    # Enable the dungeon raid loop (gate defaults off).
    (wd / "world_config.json").write_text(
        json.dumps({"schema": "world_config_v1", "dungeon": {"run_enabled": True}}, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    dng = _find_tier1_dungeon(seed)
    assert dng is not None, "no tier-1 dungeon found near origin for seed 123"
    dx, dy = dng

    write_command(
        str(wd), player_id="player1", command_type="REGISTER",
        payload={"nickname": "T", "village_name": "V", "x": 5, "y": 5},
        client_request_id="reg",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Give the player's village a known militia stack (under-strength on purpose).
    vpath = wd / "villages.json"
    vdoc = json.loads(vpath.read_text(encoding="utf-8"))
    vmap = vdoc.get("villages") or {}
    my_vid = next(vid for vid, v in vmap.items()
                  if str((v or {}).get("owner_id") or "") == "player1")
    sent = 5
    vmap[my_vid]["troops"] = {"militia": sent, "archer": 0}
    vdoc["villages"] = vmap
    vpath.write_text(json.dumps(vdoc, sort_keys=True), encoding="utf-8")

    write_command(
        str(wd), player_id="player1", command_type="DUNGEON_RAID",
        payload={"x": dx, "y": dy, "troops": {"militia": sent}, "choice": "hold"},
        client_request_id="raid1",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # The replay (written for win or loss) carries the authoritative attacker losses.
    # B1 relocated replays to replays/battle_*.json (was reports/replay_*.json); read the new location,
    # fall back to the legacy one.
    replays = sorted((wd / "replays").glob("battle_*.json")) or sorted((wd / "reports").glob("replay_*.json"))
    assert replays, "raid did not produce a replay (was the command rejected?)"
    replay = json.loads(replays[-1].read_text(encoding="utf-8"))
    losses = (((replay.get("outcome") or {}).get("losses") or {}).get("attacker") or {})
    lost_militia = int(losses.get("militia") or 0)
    assert lost_militia > 0, "an under-strength defeat should cost militia"

    # The loss must survive end-of-tick save_state (the reload fix).
    vdoc2 = json.loads(vpath.read_text(encoding="utf-8"))
    final_militia = int(
        ((vdoc2.get("villages") or {}).get(my_vid) or {}).get("troops", {}).get("militia") or 0
    )
    assert final_militia == sent - lost_militia, (
        f"expected {sent - lost_militia} militia after losses persist, got {final_militia} "
        f"(end-of-tick save_state clobbered the raid write?)"
    )
