"""Test that game/out/INDEX.json is deterministic and canonical (Game 1.1)."""

import hashlib
import json
import tempfile
from pathlib import Path

import pytest

from game.mvp.product_exports_v1 import export_game_product_artifacts_v1


def _sha256_file(path: Path) -> str:
    """Calculate SHA256 hash of file bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_index_exists_and_is_canonical():
    """Test 1: INDEX.json exists and is canonical."""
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
        (workdir / "ops").mkdir(parents=True)
        
        # Export
        result = export_game_product_artifacts_v1(
            repo_root=str(repo_root),
            workdir=str(workdir),
        )
        
        assert len(result.get("errors", [])) == 0, f"Export failed: {result.get('errors')}"
        
        # Check INDEX.json exists
        index_path = repo_root / "game" / "out" / "INDEX.json"
        assert index_path.exists(), "INDEX.json should be created"
        
        # Verify JSON parse OK
        with open(index_path, "r", encoding="utf-8") as f:
            index_data = json.load(f)
        
        assert index_data.get("schema") in ("game_export_index_v1", "game_exports_index_v1"), "Schema mismatch"
        assert "tick" in index_data, "Should have tick"
        assert "exports" in index_data, "Should have exports"


def test_index_exports_sorted_alphabetically():
    """Test 2: Exports are sorted alphabetically."""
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
        (workdir / "ops").mkdir(parents=True)
        
        # Create some Game 1.1 exports to trigger INDEX.json
        (repo_root / "game" / "out").mkdir(parents=True)
        (repo_root / "game" / "out" / "world_events_snapshot.json").write_text('{"schema": "world_events_v1"}', encoding="utf-8")
        (repo_root / "game" / "out" / "region_effects_snapshot.json").write_text('{"schema": "region_effects_v1"}', encoding="utf-8")
        
        # Export
        result = export_game_product_artifacts_v1(
            repo_root=str(repo_root),
            workdir=str(workdir),
        )
        
        # Check INDEX.json
        index_path = repo_root / "game" / "out" / "INDEX.json"
        assert index_path.exists(), "INDEX.json should be created"
        
        with open(index_path, "r", encoding="utf-8") as f:
            index_data = json.load(f)
        
        exports = index_data.get("exports", {})
        if isinstance(exports, dict):
            export_keys = list(exports.keys())
            assert export_keys == sorted(export_keys), "Export keys should be sorted alphabetically"
        else:
            export_keys = [e.get("file", "") for e in exports]
            assert export_keys == sorted(export_keys), "Export files should be sorted alphabetically"


def test_index_is_deterministic():
    """Test 3: INDEX.json is deterministic (same input → same hash)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo1 = Path(tmpdir) / "repo1"
        repo2 = Path(tmpdir) / "repo2"
        work1 = Path(tmpdir) / "work1"
        work2 = Path(tmpdir) / "work2"
        
        repo1.mkdir()
        repo2.mkdir()
        work1.mkdir()
        work2.mkdir()
        
        # Create same world state in both
        world_data = {"schema": "world_v1", "tick": 42}
        (work1 / "world.json").write_text(json.dumps(world_data, sort_keys=True), encoding="utf-8")
        (work2 / "world.json").write_text(json.dumps(world_data, sort_keys=True), encoding="utf-8")
        (work1 / "players.json").write_text("{}", encoding="utf-8")
        (work2 / "players.json").write_text("{}", encoding="utf-8")
        (work1 / "villages.json").write_text("{}", encoding="utf-8")
        (work2 / "villages.json").write_text("{}", encoding="utf-8")
        (work1 / "events.jsonl").write_text("", encoding="utf-8")
        (work2 / "events.jsonl").write_text("", encoding="utf-8")
        (work1 / "ops").mkdir(parents=True)
        (work2 / "ops").mkdir(parents=True)
        
        # Export from work1
        result1 = export_game_product_artifacts_v1(
            repo_root=str(repo1),
            workdir=str(work1),
        )
        
        # Export from work2 (same state)
        result2 = export_game_product_artifacts_v1(
            repo_root=str(repo2),
            workdir=str(work2),
        )
        
        assert len(result1.get("errors", [])) == 0, f"Export 1 failed: {result1.get('errors')}"
        assert len(result2.get("errors", [])) == 0, f"Export 2 failed: {result2.get('errors')}"
        
        # Check INDEX.json hashes match
        index1 = repo1 / "game" / "out" / "INDEX.json"
        index2 = repo2 / "game" / "out" / "INDEX.json"
        
        if index1.exists() and index2.exists():
            hash1 = _sha256_file(index1)
            hash2 = _sha256_file(index2)
            assert hash1 == hash2, f"INDEX.json should be deterministic (hash1={hash1[:16]}..., hash2={hash2[:16]}...)"


def test_index_hash_integrity():
    """Test 4: Hash integrity - INDEX.json hashes match actual file hashes."""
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
        (workdir / "ops").mkdir(parents=True)
        
        # Create some Game 1.1 exports
        (repo_root / "game" / "out").mkdir(parents=True)
        (repo_root / "game" / "out" / "world_events_snapshot.json").write_text('{"schema": "world_events_v1", "tick": 0}', encoding="utf-8")
        (repo_root / "game" / "out" / "region_effects_snapshot.json").write_text('{"schema": "region_effects_v1", "tick": 0}', encoding="utf-8")
        
        # Export
        result = export_game_product_artifacts_v1(
            repo_root=str(repo_root),
            workdir=str(workdir),
        )
        
        # Check INDEX.json
        index_path = repo_root / "game" / "out" / "INDEX.json"
        assert index_path.exists(), "INDEX.json should be created"
        
        with open(index_path, "r", encoding="utf-8") as f:
            index_data = json.load(f)
        
        exports = index_data.get("exports", {})
        if isinstance(exports, dict):
            for export_name, export_info in exports.items():
                if not isinstance(export_info, dict):
                    continue
                path_str = export_info.get("path", "")
                expected_hash = export_info.get("sha256", "")
                if path_str.startswith("game/out/"):
                    filename = path_str[len("game/out/"):]
                    file_path = repo_root / "game" / "out" / filename
                    if file_path.exists():
                        actual_hash = _sha256_file(file_path)
                        assert actual_hash == expected_hash, f"Hash mismatch for {export_name}: expected={expected_hash[:16]}..., actual={actual_hash[:16]}..."
        else:
            for export_entry in exports:
                filename = export_entry.get("file")
                expected_hash = export_entry.get("hash")
                if not filename or not expected_hash:
                    continue
                file_path = repo_root / "game" / "out" / filename
                if file_path.exists():
                    actual_hash = _sha256_file(file_path)
                    assert actual_hash == expected_hash, f"Hash mismatch for {filename}: expected={expected_hash[:16]}..., actual={actual_hash[:16]}..."
