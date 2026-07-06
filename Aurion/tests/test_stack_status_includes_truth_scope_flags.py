"""Test that stack_status.json includes truth_scope flags."""

from __future__ import annotations

import json
from pathlib import Path

from aurion.tools.stack_supervisor import _load_status, _save_status


def test_stack_status_includes_truth_scope_flags(tmp_path: Path) -> None:
    """Test that stack_status.json includes truth_scope flags for processes."""
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True)
    
    status_path = work_root / ".aurion" / "status" / "stack_status.json"
    status_path.parent.mkdir(parents=True)
    
    # Create status with processes
    status = {
        "cycle": 1,
        "processes": {
            "studio": {
                "pid": 12345,
                "alive": True,
                "truth_scope": True,
            },
            "game": {
                "pid": 12346,
                "alive": True,
                "truth_scope": False,
            },
        },
    }
    _save_status(status_path, status)
    
    # Load and verify
    loaded = _load_status(status_path)
    assert "processes" in loaded
    assert "studio" in loaded["processes"]
    assert loaded["processes"]["studio"]["truth_scope"] is True
    assert "game" in loaded["processes"]
    assert loaded["processes"]["game"]["truth_scope"] is False
