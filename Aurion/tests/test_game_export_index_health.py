"""Test game export INDEX.json and health.json."""

import hashlib
import json
import tempfile
from pathlib import Path

import pytest

from game.mvp.product_exports_v1 import export_game_product_artifacts_v1


def test_game_export_index_json():
    """Test that INDEX.json is created with all exports and hashes."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        
        # Create minimal world
        world_data = {"schema": "world_v1", "tick": 0}
        (workdir / "world.json").write_text(json.dumps(world_data, sort_keys=True), encoding="utf-8")
        (workdir / "players.json").write_text("{}", encoding="utf-8")
        (workdir / "villages.json").write_text("{}", encoding="utf-8")
        (workdir / "events.jsonl").write_text("", encoding="utf-8")
        
        # Export
        result = export_game_product_artifacts_v1(
            repo_root=str(repo_root),
            workdir=str(workdir),
        )
        
        assert len(result.get("errors", [])) == 0, f"Export failed: {result.get('errors')}"
        
        # Check INDEX.json exists
        index_path = repo_root / "game" / "out" / "INDEX.json"
        assert index_path.exists(), "INDEX.json should be created"
        
        # Verify INDEX.json content
        with open(index_path, "r", encoding="utf-8") as f:
            index_data = json.load(f)
        
        assert index_data.get("schema") in ("game_export_index_v1", "game_exports_index_v1")
        assert "exports" in index_data

        exports = index_data["exports"]
        # Accept both historical shapes:
        # - dict: {filename: {path, sha256}}
        # - list: [{file, hash}]
        if isinstance(exports, dict):
            assert len(exports) > 0, "INDEX should list exports"
            for filename, info in exports.items():
                expected_hash = (info or {}).get("sha256")
                if not expected_hash:
                    continue
                file_path = repo_root / "game" / "out" / filename
                if file_path.exists():
                    actual_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()
                    assert actual_hash == expected_hash, f"Hash mismatch for {filename}"
        else:
            assert len(exports) > 0, "INDEX should list exports"
            for export_entry in exports:
                filename = export_entry["file"]
                expected_hash = export_entry["hash"]
                file_path = repo_root / "game" / "out" / filename
                if file_path.exists():
                    actual_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()
                    assert actual_hash == expected_hash, f"Hash mismatch for {filename}"


def test_game_export_health_json():
    """Test that health.json is created with status and export counts."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        
        # Create minimal world
        world_data = {"schema": "world_v1", "tick": 42}
        (workdir / "world.json").write_text(json.dumps(world_data, sort_keys=True), encoding="utf-8")
        (workdir / "players.json").write_text("{}", encoding="utf-8")
        (workdir / "villages.json").write_text("{}", encoding="utf-8")
        (workdir / "events.jsonl").write_text("", encoding="utf-8")
        
        # Export
        result = export_game_product_artifacts_v1(
            repo_root=str(repo_root),
            workdir=str(workdir),
        )
        
        assert len(result.get("errors", [])) == 0, f"Export failed: {result.get('errors')}"
        
        # Check health.json exists
        health_path = repo_root / "game" / "out" / "health.json"
        assert health_path.exists(), "health.json should be created"
        
        # Verify health.json content
        with open(health_path, "r", encoding="utf-8") as f:
            health_data = json.load(f)
        
        assert health_data.get("schema") == "game_health_v1"
        assert health_data.get("status") == "ok"
        assert health_data.get("tick") == 42
        assert "exports_count" in health_data
        assert "errors_count" in health_data
        assert "exports" in health_data
        
        # Verify export file existence checks
        for filename, exists in health_data["exports"].items():
            file_path = repo_root / "game" / "out" / filename
            assert file_path.exists() == exists, f"Export existence check mismatch for {filename}"
