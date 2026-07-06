"""Tests for Impulse Generator (V48)."""

from __future__ import annotations

import json
from pathlib import Path

from aurion.tools.impulse_generator import (
    generate_impulses,
    write_impulses_to_backlog,
    MAX_IMPULSES_PER_RUN,
)


def test_impulse_generator_creates_deterministic_items(tmp_path: Path) -> None:
    """Test that impulse generator creates deterministic work items."""
    repo_root = tmp_path / "repo"
    work_root = tmp_path / "work"
    repo_root.mkdir()
    work_root.mkdir()
    
    # Create minimal Studio structure
    studio_dir = repo_root / "studio"
    studio_dir.mkdir()
    (studio_dir / "oracle_bridge.py").write_text("# Studio oracle bridge", encoding="utf-8")
    
    # Create minimal Game structure
    game_dir = repo_root / "game"
    game_dir.mkdir()
    (game_dir / "config.json").write_text('{"test": true}', encoding="utf-8")
    
    # Create minimal tools structure
    tools_dir = repo_root / "aurion" / "tools"
    tools_dir.mkdir(parents=True)
    (tools_dir / "test_tool.py").write_text("# Test tool", encoding="utf-8")
    
    # Generate impulses
    impulses = generate_impulses(
        repo_root=repo_root,
        work_root=work_root,
        gold_baseline_path=None,
        max_impulses=MAX_IMPULSES_PER_RUN,
    )
    
    # Should generate at least some impulses
    assert len(impulses) > 0
    assert len(impulses) <= MAX_IMPULSES_PER_RUN
    
    # Check format of each impulse
    for impulse in impulses:
        assert "goal" in impulse
        assert isinstance(impulse["goal"], str)
        assert "scope" in impulse
        assert isinstance(impulse["scope"], list)
        assert "constraints" in impulse
        assert impulse["constraints"].get("no_nondeterminism") is True
        assert "risk_level" in impulse
        assert impulse["risk_level"] == "LOW"
        assert "smoke" in impulse
        assert "required_tests" in impulse
        assert "retries_max" in impulse
        assert "impulse_id" in impulse
    
    # Second call should produce same results (deterministic)
    impulses2 = generate_impulses(
        repo_root=repo_root,
        work_root=work_root,
        gold_baseline_path=None,
        max_impulses=MAX_IMPULSES_PER_RUN,
    )
    
    # Should produce same number of impulses
    assert len(impulses2) == len(impulses)
    
    # Impulse IDs should match (deterministic)
    ids1 = {imp.get("impulse_id") for imp in impulses}
    ids2 = {imp.get("impulse_id") for imp in impulses2}
    assert ids1 == ids2


def test_write_impulses_to_backlog(tmp_path: Path) -> None:
    """Test writing impulses to backlog directory."""
    backlog_dir = tmp_path / "backlog"
    backlog_dir.mkdir()
    
    impulses = [
        {
            "goal": "TEST_IMPULSE_1",
            "scope": ["test/"],
            "constraints": {"no_nondeterminism": True},
            "risk_level": "LOW",
            "smoke": True,
            "required_tests": ["core_smoke"],
            "retries_max": 3,
            "impulse_id": "TEST_1_abc123",
        },
        {
            "goal": "TEST_IMPULSE_2",
            "scope": ["test/"],
            "constraints": {"no_nondeterminism": True},
            "risk_level": "LOW",
            "smoke": True,
            "required_tests": ["core_smoke"],
            "retries_max": 3,
            "impulse_id": "TEST_2_def456",
        },
    ]
    
    created = write_impulses_to_backlog(
        impulses=impulses,
        backlog_dir=backlog_dir,
    )
    
    assert len(created) == 2
    
    # Check files exist and are valid JSON
    for path in created:
        assert path.exists()
        obj = json.loads(path.read_text(encoding="utf-8"))
        assert "goal" in obj
        assert "impulse_id" in obj
    
    # Second call should be idempotent (skip existing files)
    created2 = write_impulses_to_backlog(
        impulses=impulses,
        backlog_dir=backlog_dir,
    )
    assert len(created2) == 0  # All files already exist


def test_impulse_generator_respects_max_limit(tmp_path: Path) -> None:
    """Test that impulse generator respects max_impulses limit."""
    repo_root = tmp_path / "repo"
    work_root = tmp_path / "work"
    repo_root.mkdir()
    work_root.mkdir()
    
    # Create structures that would trigger multiple impulses
    studio_dir = repo_root / "studio"
    studio_dir.mkdir()
    (studio_dir / "oracle_bridge.py").write_text("# Studio", encoding="utf-8")
    templates_dir = studio_dir / "templates"
    templates_dir.mkdir()
    (templates_dir / "template1.json").write_text("{}", encoding="utf-8")
    
    game_dir = repo_root / "game"
    game_dir.mkdir()
    (game_dir / "config.json").write_text("{}", encoding="utf-8")
    
    tools_dir = repo_root / "aurion" / "tools"
    tools_dir.mkdir(parents=True)
    (tools_dir / "test.py").write_text("# Test", encoding="utf-8")
    
    # Generate with max=2
    impulses = generate_impulses(
        repo_root=repo_root,
        work_root=work_root,
        gold_baseline_path=None,
        max_impulses=2,
    )
    
    assert len(impulses) <= 2


def test_impulse_generator_handles_missing_structure(tmp_path: Path) -> None:
    """Test that impulse generator handles missing directories gracefully."""
    repo_root = tmp_path / "repo"
    work_root = tmp_path / "work"
    repo_root.mkdir()
    work_root.mkdir()
    
    # No Studio, Game, or tools directories
    impulses = generate_impulses(
        repo_root=repo_root,
        work_root=work_root,
        gold_baseline_path=None,
        max_impulses=MAX_IMPULSES_PER_RUN,
    )
    
    # Should not crash, may return empty list or fewer impulses
    assert isinstance(impulses, list)
    assert len(impulses) <= MAX_IMPULSES_PER_RUN


def test_impulses_never_use_file_exists_criteria(tmp_path: Path) -> None:
    """FIX A: Test that impulses never use file_exists: criteria."""
    repo_root = tmp_path / "repo"
    work_root = tmp_path / "work"
    repo_root.mkdir()
    work_root.mkdir()
    
    # Create minimal structures
    studio_dir = repo_root / "studio"
    studio_dir.mkdir()
    (studio_dir / "oracle_bridge.py").write_text("# Studio", encoding="utf-8")
    
    game_dir = repo_root / "game"
    game_dir.mkdir()
    (game_dir / "config.json").write_text("{}", encoding="utf-8")
    
    tools_dir = repo_root / "aurion" / "tools"
    tools_dir.mkdir(parents=True)
    (tools_dir / "test.py").write_text("# Test", encoding="utf-8")
    
    # Generate impulses
    impulses = generate_impulses(
        repo_root=repo_root,
        work_root=work_root,
        gold_baseline_path=None,
        max_impulses=MAX_IMPULSES_PER_RUN,
    )
    
    # All impulses must have success_criteria with test_suite_pass, never file_exists:
    for impulse in impulses:
        assert "success_criteria" in impulse
        criteria = impulse.get("success_criteria", [])
        assert isinstance(criteria, list)
        assert len(criteria) > 0
        
        # Must have test_suite_pass
        assert "test_suite_pass" in criteria
        
        # Must NOT have file_exists:
        for criterion in criteria:
            if isinstance(criterion, str):
                assert not criterion.startswith("file_exists:"), f"Impulse {impulse.get('impulse_id')} has file_exists: criterion: {criterion}"
        
        # smoke must be False (file_exists: requires smoke=True)
        assert impulse.get("smoke") is False
        assert "required_tests" in impulse
        assert "core_smoke" in impulse.get("required_tests", [])
