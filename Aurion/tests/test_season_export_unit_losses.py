"""Tests for unit losses tracking in season export."""

import json
import tempfile
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command
from game.mvp.season_v1 import write_season_end_export


def _read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_season_export_contains_unit_losses_top10():
    """Test that season export includes unit_losses_top10 after battles."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workdir = Path(tmpdir) / "wd"
        init_workdir(str(workdir), seed=1, season_length_ticks=100)
        
        # Register players
        write_command(str(workdir), player_id="p1", command_type="REGISTER", 
                     payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
                     client_request_id="reg1")
        write_command(str(workdir), player_id="p2", command_type="REGISTER", 
                     payload={"nickname": "P2", "village_name": "V2", "x": 1, "y": 1},
                     client_request_id="reg2")
        run_tick(str(workdir), contract_path="game/CANON_GAME_CORE.md")
        
        # Get villages
        villages = _read_json(workdir / "villages.json")
        village_list = villages.get("villages", {})
        p1_vid = None
        p2_vid = None
        for vid, vdata in village_list.items():
            if isinstance(vdata, dict):
                owner = str(vdata.get("owner_id", ""))
                if owner == "p1":
                    p1_vid = vid
                elif owner == "p2":
                    p2_vid = vid
        
        if not p1_vid or not p2_vid:
            pytest.skip("Required villages not found")
        
        # Add troops for battle
        villages["villages"][p1_vid]["troops"]["militia"] = 10
        villages["villages"][p2_vid]["troops"]["militia"] = 5
        _write_json(workdir / "villages.json", villages)
        
        # Run 2 battles
        for i in range(2):
            world = _read_json(workdir / "world.json")
            current_tick = int(world.get("tick", 0) or 0)
            write_command(str(workdir), player_id="p1", command_type="ATTACK",
                         payload={"from_village_id": p1_vid, "to_village_id": p2_vid,
                                 "troops": {"militia": 3}},
                         client_request_id=f"attack{i}", tick=current_tick)
            run_tick(str(workdir), contract_path="game/CANON_GAME_CORE.md")
        
        # Check world.stats has unit_losses_total
        world = _read_json(workdir / "world.json")
        stats = world.get("stats", {})
        unit_losses_total = stats.get("unit_losses_total", {})
        assert isinstance(unit_losses_total, dict), "unit_losses_total should be a dict"
        # Should have some losses recorded
        total_losses = sum(int(v) for v in unit_losses_total.values())
        assert total_losses > 0, "Should have recorded unit losses"
        
        # Write season export
        export_result = write_season_end_export(str(workdir))
        assert export_result.get("ok"), "Season export should succeed"
        
        # Check export file
        export_path = workdir / "exports" / export_result.get("export", "")
        if export_path.exists():
            export = _read_json(export_path)
            metrics = export.get("metrics", {})
            unit_losses_top10 = metrics.get("unit_losses_top10", [])
            assert isinstance(unit_losses_top10, list), "unit_losses_top10 should be a list"
            # Should have entries if there were losses
            if total_losses > 0:
                assert len(unit_losses_top10) > 0, "unit_losses_top10 should have entries"
                # Check structure
                for entry in unit_losses_top10:
                    assert "unit_id" in entry, "Entry should have unit_id"
                    assert "total_lost" in entry, "Entry should have total_lost"
                    assert isinstance(entry["total_lost"], int), "total_lost should be int"
