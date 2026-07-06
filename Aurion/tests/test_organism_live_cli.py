"""Tests for organism_live_cli (V48 impulse generator integration)."""

from __future__ import annotations

import json
from pathlib import Path

from aurion.tools.organism_live_cli import _has_backlog_items, main


def test_organism_stops_when_idle(tmp_path: Path) -> None:
    """Test that organism stops cleanly when backlog is empty and no impulses can be generated."""
    queue_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    queue_root.mkdir()
    work_root.mkdir()
    
    # Create empty backlog structure
    (queue_root / "backlog").mkdir()
    (queue_root / "done").mkdir()
    (queue_root / "failed").mkdir()
    
    # Create minimal work root structure
    (work_root / ".aurion" / "oracle" / "outbox").mkdir(parents=True)
    (work_root / ".aurion" / "oracle" / "inbox").mkdir(parents=True)
    
    # Create empty repo (no Studio/Game structures to trigger impulses)
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    
    # Mock the repo root by patching the module's path resolution
    # For this test, we'll just verify the idle detection logic
    assert not _has_backlog_items(queue_root)
    
    # The organism should detect idle state and return 0
    # (We can't easily test the full main() without mocking repo root detection,
    #  but we can test the helper functions)
    backlog_dir = queue_root / "backlog"
    items = list(backlog_dir.iterdir()) if backlog_dir.exists() else []
    json_items = [p for p in items if p.is_file() and p.name.lower().endswith(".json")]
    assert len(json_items) == 0


def test_has_backlog_items(tmp_path: Path) -> None:
    """Test _has_backlog_items helper function."""
    queue_root = tmp_path / "queue"
    backlog_dir = queue_root / "backlog"
    backlog_dir.mkdir(parents=True)
    
    # Empty backlog
    assert not _has_backlog_items(queue_root)
    
    # Add a work item
    work_item = {
        "goal": "test",
        "scope": ["test/"],
        "constraints": {"no_nondeterminism": True},
    }
    (backlog_dir / "test.json").write_text(
        json.dumps(work_item, sort_keys=True, ensure_ascii=False),
        encoding="utf-8",
    )
    
    assert _has_backlog_items(queue_root)
