"""Test artifact_written criteria evaluator."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.runner import _artifact_written


@pytest.mark.smoke
def test_artifact_written_in_workdir(tmp_path: Path) -> None:
    """Test artifact_written finds file in workdir."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    
    # Create artifact in workdir
    artifact_path = workdir / ".aurion" / "logs" / "studio.log"
    artifact_path.parent.mkdir(parents=True)
    artifact_path.write_text("test log", encoding="utf-8")
    
    # Check criteria
    fn = _artifact_written(".aurion/logs/studio.log")
    assert fn(str(workdir)) is True, "Should find artifact in workdir"


def test_artifact_written_in_repo_root(tmp_path: Path) -> None:
    """Test artifact_written finds file in repo_root (parent of aurion/)."""
    repo_root = tmp_path / "repo"
    workdir = repo_root / "workdir"
    workdir.mkdir(parents=True)
    
    # Create aurion/ marker
    (repo_root / "aurion").mkdir()
    
    # Create artifact in repo_root
    artifact_path = repo_root / "studio" / "templates" / "manifest.json"
    artifact_path.parent.mkdir(parents=True)
    artifact_path.write_text('{"templates": []}', encoding="utf-8")
    
    # Check criteria
    fn = _artifact_written("studio/templates/manifest.json")
    assert fn(str(workdir)) is True, "Should find artifact in repo_root"


def test_artifact_written_not_found(tmp_path: Path) -> None:
    """Test artifact_written returns False when file doesn't exist."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    
    # Check criteria for non-existent file
    fn = _artifact_written(".aurion/logs/nonexistent.log")
    assert fn(str(workdir)) is False, "Should return False for non-existent file"


def test_artifact_written_unsafe_path(tmp_path: Path) -> None:
    """Test artifact_written rejects unsafe paths."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    
    # Unsafe path (directory traversal)
    fn = _artifact_written("../../etc/passwd")
    assert fn(str(workdir)) is False, "Should reject unsafe paths"
