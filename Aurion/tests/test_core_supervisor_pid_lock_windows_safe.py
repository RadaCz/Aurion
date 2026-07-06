"""Test supervisor PID lock Windows-safe (Fix 3)."""

from __future__ import annotations

from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.stack_supervisor import _check_pid_lock, _pid_alive, _write_pid_lock


@pytest.mark.smoke
def test_supervisor_pid_lock_windows_safe_stale(tmp_path: Path) -> None:
    """Test that stale PID lock is removed (Windows-safe)."""
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True)
    
    # Create lock with non-existent PID
    fake_pid = 999999
    _write_pid_lock(work_root, "test_process", fake_pid)
    
    # Check lock: should return False and remove stale lock
    result = _check_pid_lock(work_root, "test_process")
    assert result is False, "Stale lock should be removed"
    
    # Verify lock file is removed
    lock_path = work_root / ".aurion" / "locks" / "test_process.pid"
    assert not lock_path.exists(), "Stale lock file should be removed"


def test_pid_alive_nonexistent() -> None:
    """Test that _pid_alive returns False for non-existent PID."""
    fake_pid = 999999
    assert _pid_alive(fake_pid) is False, "Non-existent PID should return False"
