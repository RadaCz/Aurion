"""Test that scoreboard is deterministic (YES SOURCE OF TRUTH V1)."""

import hashlib
import json
import tempfile
from pathlib import Path

import pytest

from aurion.ops.scoreboard_v1 import compute_scoreboard, write_scoreboard
from aurion_core.canonical_json import canonical_dumps


def test_scoreboard_deterministic():
    """Test that compute_scoreboard is deterministic (same input → same output)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root1 = Path(tmpdir) / "repo1"
        repo_root2 = Path(tmpdir) / "repo2"
        work_root1 = Path(tmpdir) / "work1"
        work_root2 = Path(tmpdir) / "work2"
        queue_root1 = Path(tmpdir) / "queue1"
        queue_root2 = Path(tmpdir) / "queue2"
        
        # Create same structure in both
        for repo_root, work_root, queue_root in [(repo_root1, work_root1, queue_root1), (repo_root2, work_root2, queue_root2)]:
            repo_root.mkdir()
            work_root.mkdir()
            queue_root.mkdir()
            
            # Create same status
            status_path = work_root / ".aurion" / "status" / "stack_status.json"
            status_path.parent.mkdir(parents=True, exist_ok=True)
            status = {"cycle": 5, "counts": {"backlog": 0, "done": 2, "failed": 0, "no_progress": 0}}
            status_path.write_text(json.dumps(status, sort_keys=True), encoding="utf-8")
            
            # Create same done markers
            done_dir = work_root / ".aurion" / "status" / "done"
            done_dir.mkdir(parents=True, exist_ok=True)
            (done_dir / "item1.json").write_text('{"id": "item1"}', encoding="utf-8")
            (done_dir / "item2.json").write_text('{"id": "item2"}', encoding="utf-8")
            
            # Create same queue structure
            (queue_root / "backlog").mkdir()
            (queue_root / "done").mkdir()
            (queue_root / "failed").mkdir()
            (queue_root / "no_progress").mkdir()
        
        # Compute scoreboard for both
        scoreboard1 = compute_scoreboard(
            repo_root=repo_root1,
            work_root=work_root1,
            queue_root=queue_root1,
        )
        scoreboard2 = compute_scoreboard(
            repo_root=repo_root2,
            work_root=work_root2,
            queue_root=queue_root2,
        )
        
        # Assert: canonical JSON bytes are identical
        json1 = canonical_dumps(scoreboard1)
        json2 = canonical_dumps(scoreboard2)
        assert json1 == json2, "Scoreboard JSON should be identical for same input"
        
        # Assert: SHA256 hashes are identical
        hash1 = hashlib.sha256(json1.encode("utf-8")).hexdigest()
        hash2 = hashlib.sha256(json2.encode("utf-8")).hexdigest()
        assert hash1 == hash2, "Scoreboard hash should be identical for same input"
        
        # Assert: lists are sorted
        assert scoreboard1.get("roadmap_done_markers_ids") == sorted(scoreboard1.get("roadmap_done_markers_ids", [])), "done_markers_ids should be sorted"
        assert scoreboard2.get("roadmap_done_markers_ids") == sorted(scoreboard2.get("roadmap_done_markers_ids", [])), "done_markers_ids should be sorted"


def test_scoreboard_write_deterministic():
    """Test that write_scoreboard produces deterministic output."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        work_root = Path(tmpdir) / "work"
        queue_root = Path(tmpdir) / "queue"
        
        repo_root.mkdir()
        work_root.mkdir()
        queue_root.mkdir()
        
        # Create minimal structure
        status_path = work_root / ".aurion" / "status" / "stack_status.json"
        status_path.parent.mkdir(parents=True, exist_ok=True)
        status = {"cycle": 0}
        status_path.write_text(json.dumps(status, sort_keys=True), encoding="utf-8")
        
        (queue_root / "backlog").mkdir()
        (queue_root / "done").mkdir()
        (queue_root / "failed").mkdir()
        (queue_root / "no_progress").mkdir()
        
        # Write scoreboard twice
        write_scoreboard(repo_root=repo_root, work_root=work_root, queue_root=queue_root)
        scoreboard_path = work_root / ".aurion" / "status" / "scoreboard.json"
        bytes1 = scoreboard_path.read_bytes()
        
        # Delete and write again
        scoreboard_path.unlink()
        write_scoreboard(repo_root=repo_root, work_root=work_root, queue_root=queue_root)
        bytes2 = scoreboard_path.read_bytes()
        
        # Assert: bytes are identical
        assert bytes1 == bytes2, "Scoreboard file should be identical when written twice"
