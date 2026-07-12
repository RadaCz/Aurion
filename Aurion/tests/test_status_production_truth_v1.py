"""The resource bar's per-tick numbers must match the real production engine.

Found live (fresh guest, port 8099, worked example v_004): the food tile
showed "0/1500 ▲ +30 · full in 50t" while server-side production_applied
reports proved the REAL per-tick was {clay:5, food:5, iron:0, wood:0} and
food stayed pinned at 0 forever. Two projections in status_cli.py lied:

1. _calculate_building_effects duplicated a naive formula
   (tile × building-mult × rate) that ignores everything else the real
   engine applies — villagers workforce allocation (25% per resource by
   default cuts each rate to a quarter), faction bonuses, world multiplier.
   The UI read the naive estimate and showed 4-6x inflated rates plus a
   "full in Nt" ETA that never happens.

2. _troop_upkeep_projection mirrored ONLY the params-gated P35.1 sink
   (world.params.unit_upkeep_enabled) and reported {enabled:false, 0}
   while the economy governor's independent upkeep (economy_state.json
   upkeep_rates.food_per_10_troops — the wallet_ledger proves it drains
   every tick) ate all food production. Net food was truly <= 0, the bar
   claimed +30 with an up arrow.

The fix wires both projections to the same SSOT the tick uses:
compute_village_production_snapshot() for the estimate, and the governor's
upkeep formula mirrored (rate defaults to economy_state upkeep_rates) for
troop_upkeep. Display-only wiring — no balance numbers changed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.status_cli import read_status_summary

pytestmark = [pytest.mark.product]

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT = REPO_ROOT / "game" / "contracts" / "game_contract_v0.json"
PID = "p1"


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _wj(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _setup_world(tmp_path: Path) -> Path:
    wd = tmp_path
    init_workdir(str(wd), seed=1, season_length_ticks=300)
    write_command(str(wd), PID, "REGISTER",
                  {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
                  client_request_id="reg")
    run_tick(str(wd), contract_path=str(CONTRACT))
    return wd


def test_estimated_production_matches_the_real_engine_snapshot(tmp_path):
    wd = _setup_world(tmp_path)

    # Enable villagers workforce allocation (the mechanic the naive formula
    # ignored — 25% default allocation cuts each per-tick to a quarter).
    cfg_p = wd / "world_config.json"
    cfg = _rj(cfg_p) if cfg_p.exists() else {}
    cfg["villagers"] = {"enabled": True,
                        "default_alloc_milli": {"wood": 250, "clay": 250, "iron": 250, "food": 250}}
    _wj(cfg_p, cfg)
    run_tick(str(wd), contract_path=str(CONTRACT))  # tick applies villagers state

    status = read_status_summary(str(wd), PID)
    est = status["village"]["building_effects"]["estimated_base_production_per_tick"]

    # Ground truth: the exact engine snapshot the tick applies.
    from game.mvp.production_engine import compute_village_production_snapshot
    from game.mvp.world_config import load_world_config
    from game.world.map_generator import get_tile

    world = _rj(wd / "world.json")
    seed = int(world.get("seed") or 1)
    params = world.get("params") or {}
    villages = _rj(wd / "villages.json")["villages"]
    vid = sorted([k for k, vv in villages.items()
                  if str(vv.get("owner_id") or "") == PID])[0]
    v = villages[vid]
    players = _rj(wd / "players.json")["players"]

    snap = compute_village_production_snapshot(
        v, players.get(PID) or {},
        world={"seed": seed, "production_multiplier": 1.0, "params": params},
        world_config=load_world_config(str(wd)),
        get_tile=lambda x, y: get_tile(int(x), int(y), str(seed)),
        factions_doc={},
        ruleset_params=params,
        storage_bonus=float(v.get("storage_bonus") or 0.0),
    )
    real = {k: int(snap["per_tick"].get(k, 0) or 0) for k in ("wood", "clay", "iron", "food")}
    shown = {k: int(est.get(k, 0) or 0) for k in ("wood", "clay", "iron", "food")}

    assert shown == real, (
        f"resource bar estimate {shown} must equal the real engine per-tick "
        f"{real} — a naive duplicate formula ignores villagers allocation "
        f"and shows inflated rates the player never receives"
    )


def test_troop_upkeep_projection_mirrors_the_governor_drain(tmp_path):
    wd = _setup_world(tmp_path)

    # The governor's upkeep runs regardless of world.params.unit_upkeep_enabled
    # (absent here) — the projection must reflect it, not claim "no upkeep".
    _wj(wd / "economy_state.json", {
        "schema": "economy_state_v1", "schema_version": 1, "tick": 1,
        "tax_rates": {}, "caps": {},
        "fees": {},
        "upkeep_rates": {"food_per_10_troops": 67},
        "alerts": [], "last_adjust_tick": 1,
    })
    # give the village troops so the drain is nonzero
    vpath = wd / "villages.json"
    vdoc = _rj(vpath)
    vid = sorted([k for k, vv in vdoc["villages"].items()
                  if str(vv.get("owner_id") or "") == PID])[0]
    vdoc["villages"][vid].setdefault("troops", {})["militia"] = 2
    _wj(vpath, vdoc)

    status = read_status_summary(str(wd), PID)
    up = status["troop_upkeep"]

    # governor formula: ceil(total_troops * rate / 10) = ceil(2*67/10) = 14
    assert up["enabled"] is True, (
        f"troop_upkeep must report enabled while the governor drains food "
        f"every tick (ledger-proven), got {up}"
    )
    assert int(up["food_per_tick"]) == 14, (
        f"expected the governor's drain 14 food/tick (2 troops x rate 67), got {up}"
    )
