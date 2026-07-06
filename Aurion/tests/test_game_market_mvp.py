"""Test Market settlement MVP (D4)."""

import json
import tempfile
from pathlib import Path

import pytest

from game.mvp.market_settlement_mvp_v1 import settle_market_mvp


def test_game_market_mvp_deterministic_orderbook():
    """Test that orderbook is deterministic (sorted by offer_id)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        (workdir / "ops").mkdir(parents=True)
        
        # Create minimal world.json
        world_data = {"schema": "world_v1", "tick": 0}
        (workdir / "world.json").write_text(json.dumps(world_data, sort_keys=True), encoding="utf-8")
        
        # Create minimal market.json with offers (unsorted order to test sorting)
        market_data = {
            "schema": "market_v0",
            "offers": {
                "offer_z": {"seller_id": "seller_3", "give": {"wood": 10}, "get": {"food": 5}, "status": "ACTIVE"},
                "offer_a": {"seller_id": "seller_1", "give": {"wood": 5}, "get": {"food": 3}, "status": "ACTIVE"},
                "offer_m": {"seller_id": "seller_2", "give": {"clay": 8}, "get": {"iron": 4}, "status": "ACTIVE"},
            },
            "jobs": {},
        }
        (workdir / "market.json").write_text(json.dumps(market_data, sort_keys=True), encoding="utf-8")
        
        # Create minimal villages.json
        villages_data = {"schema": "villages_v0", "villages": {}}
        (workdir / "villages.json").write_text(json.dumps(villages_data, sort_keys=True), encoding="utf-8")
        
        # Create economy_state.json (for fee sink)
        economy_state_data = {
            "market_fee_sink_total": 100,
            "market_cross_region_fee_total": 50,
        }
        (workdir / "economy_state.json").write_text(json.dumps(economy_state_data, sort_keys=True), encoding="utf-8")
        
        # Settle market
        result = settle_market_mvp(
            repo_root=repo_root,
            workdir=workdir,
            tick=0,
        )
        
        # Verify result
        assert "orderbook" in result
        assert "export_path" in result
        assert "export_hash" in result
        assert "fee_sink_total" in result
        
        # Verify orderbook is sorted by offer_id
        orderbook = result["orderbook"]
        offer_ids = [o["offer_id"] for o in orderbook]
        assert offer_ids == sorted(offer_ids), "Orderbook should be sorted by offer_id (deterministic)"
        
        # Verify export file exists
        export_path = Path(result["export_path"])
        assert export_path.exists(), "Export file should be created"
        assert export_path.name == "market_snapshot.json"
        
        # Verify export content
        with open(export_path, "r", encoding="utf-8") as f:
            export_data = json.load(f)
        
        assert export_data["schema"] == "market_settlement_mvp_v1"
        assert export_data["tick"] == 0
        assert "orderbook" in export_data
        assert "fee_sink_total" in export_data
        assert export_data["fee_sink_total"] == 100
        
        # Verify orderbook in export is sorted
        export_orderbook = export_data["orderbook"]
        export_offer_ids = [o["offer_id"] for o in export_orderbook]
        assert export_offer_ids == sorted(export_offer_ids), "Export orderbook should be sorted"
        
        # Verify hash matches
        import hashlib
        from aurion_core.canonical_json import canonical_dumps
        expected_hash = hashlib.sha256(canonical_dumps(export_data).encode("utf-8")).hexdigest()
        assert result["export_hash"] == expected_hash


def test_game_market_mvp_fee_sink():
    """Test that fee sink totals are exported."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        (workdir / "ops").mkdir(parents=True)
        
        # Create minimal world.json
        world_data = {"schema": "world_v1", "tick": 0}
        (workdir / "world.json").write_text(json.dumps(world_data, sort_keys=True), encoding="utf-8")
        
        # Create minimal market.json
        market_data = {"schema": "market_v0", "offers": {}, "jobs": {}}
        (workdir / "market.json").write_text(json.dumps(market_data, sort_keys=True), encoding="utf-8")
        
        # Create minimal villages.json
        villages_data = {"schema": "villages_v0", "villages": {}}
        (workdir / "villages.json").write_text(json.dumps(villages_data, sort_keys=True), encoding="utf-8")
        
        # Create economy_state.json with fee sink
        economy_state_data = {
            "market_fee_sink_total": 500,
            "market_cross_region_fee_total": 200,
        }
        (workdir / "economy_state.json").write_text(json.dumps(economy_state_data, sort_keys=True), encoding="utf-8")
        
        # Settle market
        result = settle_market_mvp(
            repo_root=repo_root,
            workdir=workdir,
            tick=0,
        )
        
        # Verify fee sink totals
        assert result["fee_sink_total"] == 500
        assert "export_path" in result
        
        # Verify export contains fee sink
        export_path = Path(result["export_path"])
        with open(export_path, "r", encoding="utf-8") as f:
            export_data = json.load(f)
        
        assert export_data["fee_sink_total"] == 500
        assert export_data["cross_region_fee_total"] == 200
