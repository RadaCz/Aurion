"""D1.3.1: occupancy command inventory A/B + category-A behavior."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_content_migration_v1 import apply_tier2_bridge_migration
from game.world.map_poi_occupancy_guard_v1 import REJECT_REASON

REPO = Path(__file__).resolve().parents[1]
CONTRACT = REPO / "game" / "contracts" / "game_contract_v0.json"

# Explicit architecture verdicts (review artifact).
OCCUPANCY_COMMAND_VERDICTS = {
    "REGISTER": "A",
    "FOUND_VILLAGE": "A",
    "CLAIM_TILE": "A",
    "CAPTURE_TILE": "B",
    "CONQUER_VILLAGE": "B",
    "RESETTLE_VILLAGE": "B",
}

CATEGORY_B_INVARIANTS = {
    "CAPTURE_TILE": "requires existing owners[key]; cannot claim unowned POI tile",
    "CONQUER_VILLAGE": "mutates owner of existing village at fixed coords",
    "RESETTLE_VILLAGE": "mutates owner of existing ruins village at fixed coords",
}


def _expand_map_radius(wd: Path, radius: int = 25) -> None:
    meta = json.loads((wd / "world_meta.json").read_text(encoding="utf-8"))
    meta["map_radius"] = int(radius)
    (wd / "world_meta.json").write_text(json.dumps(meta, sort_keys=True) + "\n", encoding="utf-8")


def _bandit_xy(wd: Path) -> tuple[int, int]:
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    bandit = next(
        a for a in (world.get("map_content_migrations_v1") or {}).get("tier2_bridge", {}).get("tier2_anchors", [])
        if a.get("template_key") == "bandit_camp_01"
    )
    return int(bandit["x"]), int(bandit["y"])


def _reason_for_command(wd: Path, cmd_type: str) -> str | None:
    audit = json.loads((wd / "audit.json").read_text(encoding="utf-8"))
    for c in audit.get("commands_applied") or []:
        if isinstance(c, dict) and str(c.get("type") or "") == cmd_type:
            return str(((c.get("result") or {}).get("reason") or "")) or None
    return None


@pytest.mark.parametrize("command,verdict", sorted(OCCUPANCY_COMMAND_VERDICTS.items()))
def test_occupancy_command_verdict_catalog(command: str, verdict: str) -> None:
    assert verdict in {"A", "B"}
    if verdict == "B":
        assert command in CATEGORY_B_INVARIANTS


@pytest.mark.parametrize("command", [c for c, v in OCCUPANCY_COMMAND_VERDICTS.items() if v == "A"])
def test_category_a_rejects_poi_tile_without_partial_mutation(tmp_path: Path, command: str) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=50)
    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    _expand_map_radius(tmp_path)
    ax, ay = _bandit_xy(tmp_path)

    if command == "REGISTER":
        write_command(str(tmp_path), "p1", "REGISTER", {"nickname": "P", "village_name": "V", "x": ax, "y": ay}, "reg")
    elif command == "FOUND_VILLAGE":
        write_command(str(tmp_path), "p1", "FOUND_VILLAGE", {"name": "V", "x": ax, "y": ay}, "fv")
    elif command == "CLAIM_TILE":
        write_command(str(tmp_path), "p1", "REGISTER", {"nickname": "P", "village_name": "V", "x": ax, "y": ay - 1}, "reg")
        run_tick(str(tmp_path), contract_path=str(CONTRACT))
        write_command(str(tmp_path), "p1", "CLAIM_TILE", {"x": ax, "y": ay}, "claim")
    else:
        pytest.fail(f"unhandled category A command: {command}")

    villages_before = json.loads((tmp_path / "villages.json").read_text(encoding="utf-8")).get("villages") or {}
    run_tick(str(tmp_path), contract_path=str(CONTRACT))
    villages_after = json.loads((tmp_path / "villages.json").read_text(encoding="utf-8")).get("villages") or {}
    owners = json.loads((tmp_path / "tiles.json").read_text(encoding="utf-8")).get("owners") or {}

    assert _reason_for_command(tmp_path, command) == REJECT_REASON
    assert f"{ax},{ay}" not in owners
    if command in ("REGISTER", "FOUND_VILLAGE"):
        assert not any(isinstance(v, dict) and str(v.get("owner_id") or "") == "p1" for v in villages_after.values())
    if command == "REGISTER":
        assert "p1" not in (json.loads((tmp_path / "players.json").read_text(encoding="utf-8")).get("players") or {})
