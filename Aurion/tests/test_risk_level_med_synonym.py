"""Test that risk_level MED is accepted as synonym for MEDIUM (PART 1.2)."""

import pytest

from aurion.tools.backlog_loop_cli import _risk_rank


def test_risk_rank_med_synonym():
    """Test that _risk_rank accepts MED as synonym for MEDIUM."""
    # MED should return 1 (same as MEDIUM)
    assert _risk_rank("MED") == 1
    assert _risk_rank("med") == 1
    assert _risk_rank("Med") == 1
    
    # MEDIUM should still work
    assert _risk_rank("MEDIUM") == 1
    assert _risk_rank("medium") == 1
    
    # Other values should still work
    assert _risk_rank("LOW") == 0
    assert _risk_rank("HIGH") == 2
    
    # Invalid values should still fail
    with pytest.raises(ValueError, match="risk_level must be one of"):
        _risk_rank("INVALID")
    with pytest.raises(ValueError, match="risk_level must be one of"):
        _risk_rank("MEDIUM_HIGH")
