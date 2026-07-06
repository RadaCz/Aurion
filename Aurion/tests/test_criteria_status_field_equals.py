"""Test status_field_equals criteria evaluator."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.runner import _status_field_equals


@pytest.mark.smoke
def test_status_field_equals_true(tmp_path: Path) -> None:
    """Test status_field_equals finds matching value."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    
    # Create stack_status.json
    status_dir = workdir / ".aurion" / "status"
    status_dir.mkdir(parents=True)
    status_path = status_dir / "stack_status.json"
    status_data = {
        "processes": {
            "studio": {"alive": True, "pid": 12345},
            "game": {"alive": False, "pid": None},
        },
        "cycle": 1,
    }
    status_path.write_text(
        json.dumps(status_data, sort_keys=True),
        encoding="utf-8"
    )
    
    # Check criteria
    fn = _status_field_equals("processes.studio.alive==true")
    assert fn(str(workdir)) is True, "Should match true value"
    
    fn2 = _status_field_equals("processes.game.alive=false")
    assert fn2(str(workdir)) is True, "Should match false value"
    
    fn3 = _status_field_equals("cycle=1")
    assert fn3(str(workdir)) is True, "Should match numeric value"


def test_status_field_equals_false(tmp_path: Path) -> None:
    """Test status_field_equals returns False for non-matching value."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    
    # Create stack_status.json
    status_dir = workdir / ".aurion" / "status"
    status_dir.mkdir(parents=True)
    status_path = status_dir / "stack_status.json"
    status_data = {
        "processes": {
            "studio": {"alive": True},
        },
    }
    status_path.write_text(
        json.dumps(status_data, sort_keys=True),
        encoding="utf-8"
    )
    
    # Check criteria (non-matching)
    fn = _status_field_equals("processes.studio.alive==false")
    assert fn(str(workdir)) is False, "Should return False for non-matching value"


def test_status_field_equals_missing_file(tmp_path: Path) -> None:
    """Test status_field_equals returns False when status file doesn't exist."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    
    # Check criteria (no status file)
    fn = _status_field_equals("processes.studio.alive==true")
    assert fn(str(workdir)) is False, "Should return False when status file missing"


def test_status_field_equals_missing_field(tmp_path: Path) -> None:
    """Test status_field_equals returns False when field doesn't exist."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    
    # Create stack_status.json without the field
    status_dir = workdir / ".aurion" / "status"
    status_dir.mkdir(parents=True)
    status_path = status_dir / "stack_status.json"
    status_data = {"cycle": 1}
    status_path.write_text(
        json.dumps(status_data, sort_keys=True),
        encoding="utf-8"
    )
    
    # Check criteria (missing field)
    fn = _status_field_equals("processes.studio.alive==true")
    assert fn(str(workdir)) is False, "Should return False when field missing"
