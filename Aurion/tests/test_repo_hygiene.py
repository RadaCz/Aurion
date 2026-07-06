"""Test repo hygiene: no tmp artifacts under game/mvp."""

from pathlib import Path
import pytest


def test_no_tmp_artifacts_in_game_mvp():
    """Test that game/mvp/ contains no temporary artifacts."""
    repo_root = Path(__file__).resolve().parents[1]
    game_mvp = repo_root / "game" / "mvp"
    
    if not game_mvp.exists():
        pytest.skip("game/mvp directory not found")
    
    forbidden_patterns = [
        "_tmp_",
        "_temp_",
        ".tmp",
        ".temp",
        "_write_test",
        "_test_write",
        "test_output",
        "tmp_output",
    ]
    
    violations = []
    for path in game_mvp.rglob("*"):
        if not path.is_file():
            continue
        
        filename = path.name
        for pattern in forbidden_patterns:
            if pattern.lower() in filename.lower():
                violations.append(str(path.relative_to(repo_root)))
                break
    
    assert len(violations) == 0, f"Found tmp artifacts in game/mvp/: {violations}"
