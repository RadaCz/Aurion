"""KROK 142: Guard test - HUD daily goal uses d.daily_quest, not d.quests.daily.

This test prevents regression of daily goal source in HUD.
Daily quest comes from /api/game/state as d.daily_quest, not d.quests.daily.
"""

import pytest
from pathlib import Path

pytestmark = [pytest.mark.ui]

def test_ui_hud_daily_source():
    """Fail if HUD uses d.quests.daily instead of d.daily_quest."""
    repo_root = Path(__file__).parent.parent
    ui_file = repo_root / "clients" / "telegram_mini_app" / "static" / "ui" / "ui_tabs_impl.js"
    
    if not ui_file.exists():
        pytest.skip(f"UI file not found: {ui_file}")
    
    try:
        content = ui_file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        pytest.fail(f"Failed to read {ui_file}: {e}")
    
    # Check for wrong pattern (d.quests.daily)
    if "d.quests.daily" in content or "d.quests && Array.isArray(d.quests.daily)" in content:
        pytest.fail(
            "HUD daily goal uses d.quests.daily (wrong source). "
            "Should use d.daily_quest from /api/game/state. "
            "See KROK 138.1 fix."
        )
    
    # Check for correct pattern (d.daily_quest)
    if "d.daily_quest" not in content:
        pytest.fail(
            "HUD daily goal does not use d.daily_quest. "
            "Should read from d.daily_quest (from /api/game/state). "
            "See KROK 138.1 fix."
        )
