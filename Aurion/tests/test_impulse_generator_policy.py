"""Tests for BLOCKER 5: impulse generator must not create policy-reject smoke items."""

from __future__ import annotations

from pathlib import Path

from aurion.tools.impulse_generator import generate_impulses
from aurion.tools.backlog_loop_cli import _policy_gate_work_item


def test_impulses_do_not_policy_reject_due_to_smoke_anchor(tmp_path: Path) -> None:
    """Test that generated impulses pass policy gate without smoke anchor rejection."""
    repo_root = tmp_path / "repo"
    work_root = tmp_path / "work"
    repo_root.mkdir()
    work_root.mkdir()
    
    # Create test files for impulse generators
    (repo_root / "studio").mkdir()
    (repo_root / "studio" / "oracle_bridge.py").write_text("def build_studio_oracle_request(): pass")
    (repo_root / "studio" / "templates").mkdir()
    (repo_root / "studio" / "templates" / "template1.json").write_text("{}")
    
    (repo_root / "game").mkdir()
    (repo_root / "tests").mkdir()
    (repo_root / "tests" / "test_game_foo.py").write_text("# test")
    
    (repo_root / "aurion" / "tools").mkdir(parents=True)
    (repo_root / "aurion" / "tools" / "test_tool.py").write_text("# tool")
    
    impulses = generate_impulses(
        repo_root=repo_root,
        work_root=work_root,
        max_impulses=5,
    )
    
    # Verify all impulses pass policy gate
    for impulse in impulses:
        policy_errors = _policy_gate_work_item(impulse)
        
        # BLOCKER 5: smoke=True impulses must have success_criteria with file_exists:<path>
        if impulse.get("smoke") is True:
            assert "policy: smoke requires success_criteria file_exists:<path>" not in policy_errors
            # Verify success_criteria contains file_exists
            success_criteria = impulse.get("success_criteria", [])
            has_file_exists = any(
                isinstance(c, str) and c.startswith("file_exists:")
                for c in success_criteria
            )
            assert has_file_exists, f"Impulse {impulse.get('goal')} with smoke=True must have file_exists in success_criteria"
        
        # All impulses should pass policy gate
        assert len(policy_errors) == 0, f"Impulse {impulse.get('goal')} failed policy gate: {policy_errors}"
