"""Test that game export has no broad-except (GAME EXPORT HARDENING V1.2.1)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]


@pytest.mark.smoke
def test_game_export_no_broad_except() -> None:
    """Test that product_exports_v1.py has no except Exception or bare except."""
    export_file = Path(__file__).parent.parent / "game" / "mvp" / "product_exports_v1.py"
    assert export_file.exists(), "product_exports_v1.py should exist"
    
    content = export_file.read_text(encoding="utf-8")
    
    # Check for broad-except patterns
    broad_except_patterns = [
        r"except\s+Exception\s*:",
        r"except\s+Exception\s+as\s+\w+:",
        r"except\s*:",
    ]
    
    for pattern in broad_except_patterns:
        matches = re.findall(pattern, content)
        assert len(matches) == 0, f"Found broad-except pattern '{pattern}': {matches}"
    
    # Verify explicit exception handling exists
    explicit_except_pattern = r"except\s+\([^)]+\)\s+as\s+\w+:"
    explicit_matches = re.findall(explicit_except_pattern, content)
    assert len(explicit_matches) > 0, "Should have explicit exception handling"


def test_ticker_service_no_broad_except_in_export() -> None:
    """Test that ticker_service.py has no broad-except in export block."""
    ticker_file = Path(__file__).parent.parent / "clients" / "ticker" / "ticker_service.py"
    assert ticker_file.exists(), "ticker_service.py should exist"
    
    content = ticker_file.read_text(encoding="utf-8")
    
    # Find export block (between "GAME PRODUCT AUTONOMY" and "return result")
    export_start = content.find("GAME PRODUCT AUTONOMY V1.2: Export")
    export_end = content.find("return result", export_start)
    
    assert export_start >= 0, "Should find export block"
    assert export_end >= 0, "Should find end of export block"
    
    export_block = content[export_start:export_end]
    
    # Check for broad-except in export block
    broad_except_patterns = [
        r"except\s+Exception\s*:",
        r"except\s+Exception\s+as\s+\w+:",
        r"except\s*:",
    ]
    
    for pattern in broad_except_patterns:
        matches = re.findall(pattern, export_block)
        assert len(matches) == 0, f"Found broad-except pattern '{pattern}' in export block: {matches}"
