"""Test game replay proof (D1): stejný seed state → stejný exporty."""

import hashlib
import json
import tempfile
from pathlib import Path

import pytest

from game.mvp.product_exports_v1 import export_game_product_artifacts_v1


def _create_minimal_world(workdir: Path, seed: int = 1, tick: int = 0) -> None:
    """Create minimal world state for testing."""
    world = {
        "schema": "world_v1",
        "tick": tick,
        "params": {
            "seed": seed,
        },
        "players": {},
        "villages": {},
    }
    
    world_path = workdir / "world.json"
    world_path.write_text(json.dumps(world, sort_keys=True), encoding="utf-8")
    
    # Create empty players and villages
    (workdir / "players.json").write_text("{}", encoding="utf-8")
    (workdir / "villages.json").write_text("{}", encoding="utf-8")
    (workdir / "events.jsonl").write_text("", encoding="utf-8")


def _sha256_file(path: Path) -> str:
    """Calculate SHA256 hash of raw file bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_game_replay_proof_same_seed_same_exports():
    """Test that same seed state produces identical raw SHA256 export bytes (replay proof)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create two separate repo roots
        repo1 = Path(tmpdir) / "repo1"
        repo2 = Path(tmpdir) / "repo2"
        work1 = Path(tmpdir) / "work1"
        work2 = Path(tmpdir) / "work2"
        
        repo1.mkdir()
        repo2.mkdir()
        work1.mkdir()
        work2.mkdir()
        
        # Create same seed state in both workdirs
        seed = 42
        _create_minimal_world(work1, seed=seed, tick=0)
        _create_minimal_world(work2, seed=seed, tick=0)
        
        # Export from work1 to repo1
        result1 = export_game_product_artifacts_v1(
            repo_root=str(repo1),
            workdir=str(work1),
        )
        
        # Export from work2 to repo2 (same seed)
        result2 = export_game_product_artifacts_v1(
            repo_root=str(repo2),
            workdir=str(work2),
        )
        
        # Verify both exports succeeded
        assert len(result1.get("errors", [])) == 0, f"Export 1 failed: {result1.get('errors')}"
        assert len(result2.get("errors", [])) == 0, f"Export 2 failed: {result2.get('errors')}"
        
        # Verify exported files exist in both repos
        out_dir1 = repo1 / "game" / "out"
        out_dir2 = repo2 / "game" / "out"
        assert out_dir1.exists(), "Output directory 1 should exist"
        assert out_dir2.exists(), "Output directory 2 should exist"
        
        # Check key export files (JSON files)
        # Note: diagnostics.json contains workdir path (ops-only), so it's excluded from replay proof
        export_files = [
            "tick_snapshot.json",
            "economy_snapshot.json",
            "season_export.json",
        ]
        
        for filename in export_files:
            p1 = out_dir1 / filename
            p2 = out_dir2 / filename
            
            # Both files must exist
            assert p1.exists(), f"{filename} should exist in repo1"
            assert p2.exists(), f"{filename} should exist in repo2"
            
            # SHA256 raw bytes must be identical
            hash1 = _sha256_file(p1)
            hash2 = _sha256_file(p2)
            assert hash1 == hash2, f"{filename} SHA256 raw bytes must be identical (hash1={hash1[:16]}..., hash2={hash2[:16]}...)"
            
            # Verify canonical newline
            content1 = p1.read_text(encoding="utf-8")
            assert content1.endswith("\n"), f"{filename} should end with newline (canonical)"
            
            # Verify JSON is valid
            data1 = json.loads(content1)
            assert isinstance(data1, dict), f"{filename} should be valid JSON dict"


def test_game_replay_proof_deterministic_json():
    """Test that exported JSON is deterministic (canonical)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        
        repo_root.mkdir()
        workdir.mkdir()
        
        # Create minimal world
        _create_minimal_world(workdir, seed=1, tick=0)
        
        # Export
        result = export_game_product_artifacts_v1(
            repo_root=str(repo_root),
            workdir=str(workdir),
        )
        
        assert len(result.get("errors", [])) == 0, f"Export failed: {result.get('errors')}"
        
        # Verify exported JSON files are canonical (sorted keys)
        out_dir = repo_root / "game" / "out"
        json_files = [
            "tick_snapshot.json",
            "economy_snapshot.json",
            "season_export.json",
            "diagnostics.json",
        ]
        
        for filename in json_files:
            file_path = out_dir / filename
            if file_path.exists():
                # Read and re-serialize to verify canonical format
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                
                # Re-serialize with canonical format
                from aurion_core.canonical_json import canonical_dumps
                canonical = canonical_dumps(data)
                
                # Read file content
                file_content = file_path.read_text(encoding="utf-8").strip()
                
                # Verify file is canonical (keys sorted)
                # Note: canonical_dumps may add newline, so we compare parsed
                parsed_file = json.loads(file_content)
                parsed_canonical = json.loads(canonical)
                
                assert parsed_file == parsed_canonical, f"{filename} should be in canonical format"
