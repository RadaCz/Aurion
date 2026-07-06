"""D1.3.1: POI occupancy guard on claim/register production paths."""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_content_migration_v1 import apply_tier2_bridge_migration
from game.world.map_poi_anchors_v1 import tier2_anchors_for_seed
from game.world.map_poi_occupancy_guard_v1 import REJECT_REASON

REPO = Path(__file__).resolve().parents[1]
CONTRACT = REPO / "game" / "contracts" / "game_contract_v0.json"


def _expand_map_radius(wd: Path, radius: int = 25) -> None:
    meta_path = wd / "world_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["map_radius"] = int(radius)
    meta_path.write_text(json.dumps(meta, sort_keys=True) + "\n", encoding="utf-8")


def _register_and_tick(wd: Path, *, x: int, y: int) -> dict:
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P", "village_name": "V", "x": x, "y": y}, "reg")
    run_tick(str(wd), contract_path=str(CONTRACT))
    tiles = json.loads((wd / "tiles.json").read_text(encoding="utf-8"))
    return tiles


def test_claim_tile_on_t2_anchor_rejected(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=50)
    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    _expand_map_radius(tmp_path)
    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    bandit = next(
        a for a in (world.get("map_content_migrations_v1") or {}).get("tier2_bridge", {}).get("tier2_anchors", [])
        if a.get("template_key") == "bandit_camp_01"
    )
    ax, ay = int(bandit["x"]), int(bandit["y"])
    write_command(str(tmp_path), "p1", "REGISTER", {"nickname": "P", "village_name": "V", "x": ax, "y": ay - 1}, "reg")
    run_tick(str(tmp_path), contract_path=str(CONTRACT))

    write_command(str(tmp_path), "p1", "CLAIM_TILE", {"x": ax, "y": ay}, "claim_poi")
    run_tick(str(tmp_path), contract_path=str(CONTRACT))
    owners = json.loads((tmp_path / "tiles.json").read_text(encoding="utf-8")).get("owners") or {}
    assert f"{ax},{ay}" not in owners

    audit = json.loads((tmp_path / "audit.json").read_text(encoding="utf-8"))
    cmds = audit.get("commands_applied") or []
    assert any(
        str(((c.get("result") or {}).get("reason") or "")) == REJECT_REASON
        for c in cmds
        if isinstance(c, dict) and str(c.get("type") or "") == "CLAIM_TILE"
    )


def test_register_on_t2_anchor_rejected_without_partial_mutation(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=50)
    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    _expand_map_radius(tmp_path)
    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    bandit = next(
        a for a in (world.get("map_content_migrations_v1") or {}).get("tier2_bridge", {}).get("tier2_anchors", [])
        if a.get("template_key") == "bandit_camp_01"
    )
    ax, ay = int(bandit["x"]), int(bandit["y"])
    write_command(str(tmp_path), "p2", "REGISTER", {"nickname": "Q", "village_name": "W", "x": ax, "y": ay}, "reg2")
    run_tick(str(tmp_path), contract_path=str(CONTRACT))
    players = json.loads((tmp_path / "players.json").read_text(encoding="utf-8")).get("players") or {}
    villages = json.loads((tmp_path / "villages.json").read_text(encoding="utf-8")).get("villages") or {}
    assert "p2" not in players
    assert not any(isinstance(v, dict) and str(v.get("owner_id") or "") == "p2" for v in villages.values())
