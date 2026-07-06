"""637 — Demo Data Reset Contract: reset only demo paths, never source/tests/docs."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests._helpers.cmd_text import read_root_cmd, root_cmd_exists

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_reset_demo_state_dry_run_no_deletions_v1(tmp_path: Path) -> None:
    """dry_run=True returns deleted list but deletes nothing."""
    from tools.reset_demo_state_v1 import reset_demo_state

    # plant a fake demo file inside tmp/
    fake_tmp = ROOT / "tmp"
    fake_tmp.mkdir(exist_ok=True)
    fake = fake_tmp / "demo_637_test_canary.txt"
    fake.write_text("canary", encoding="utf-8")

    try:
        result = reset_demo_state(dry_run=True)
        assert result["dry_run"] is True
        assert fake.exists(), "dry_run deleted the file — must not delete"
    finally:
        if fake.exists():
            fake.unlink()


def test_reset_demo_state_deletes_demo_tmp_v1(tmp_path: Path) -> None:
    """reset_demo_state deletes tmp/demo* paths."""
    from tools.reset_demo_state_v1 import reset_demo_state

    fake_tmp = ROOT / "tmp"
    fake_tmp.mkdir(exist_ok=True)
    fake = fake_tmp / "demo_637_deleteme.txt"
    fake.write_text("deleteme", encoding="utf-8")

    try:
        result = reset_demo_state(dry_run=False)
        assert not fake.exists(), "demo file not deleted"
        assert result["errors"] == []
    finally:
        if fake.exists():
            fake.unlink()


def test_reset_demo_state_never_deletes_tests_v1() -> None:
    """reset_demo_state never touches tests/ directory."""
    from tools.reset_demo_state_v1 import _is_safe_to_delete

    tests_dir = ROOT / "tests"
    assert not _is_safe_to_delete(tests_dir), "tests/ must never be safe to delete"


def test_reset_demo_state_never_deletes_source_v1() -> None:
    """reset_demo_state never deletes game/, studio/, aurion_core/, tools/."""
    from tools.reset_demo_state_v1 import _is_safe_to_delete

    protected = [
        ROOT / "game",
        ROOT / "studio",
        ROOT / "aurion_core",
        ROOT / "tools",
        ROOT / "docs",
    ]
    for p in protected:
        assert not _is_safe_to_delete(p), f"{p.name}/ must never be safe to delete"


def test_reset_demo_state_only_deletes_demo_prefix_v1(tmp_path: Path) -> None:
    """_is_safe_to_delete returns False for non-demo names in tmp/."""
    from tools.reset_demo_state_v1 import _is_safe_to_delete

    fake_tmp = ROOT / "tmp"
    fake_tmp.mkdir(exist_ok=True)

    # should be safe
    assert _is_safe_to_delete(fake_tmp / "demo_something")
    # should NOT be safe
    assert not _is_safe_to_delete(fake_tmp / "gold_something")
    assert not _is_safe_to_delete(fake_tmp / "manifest.json")
    assert not _is_safe_to_delete(fake_tmp / "tests_something")


def test_reset_demo_state_cmd_launcher_exists_v1() -> None:
    """RUN_RESET_DEMO_STATE.cmd exists and references reset_demo_state_v1.py."""
    assert root_cmd_exists("RUN_RESET_DEMO_STATE.cmd"), "RUN_RESET_DEMO_STATE.cmd missing"
    src = read_root_cmd("RUN_RESET_DEMO_STATE.cmd")
    assert "reset_demo_state_v1.py" in src
    assert "NEVER" in src or "never" in src.lower()
