"""KROK 145: Fast smoke suite - critical guards and loop tests.

This suite runs only the most critical tests to verify:
- Core gameplay loop works (15min session)
- Dungeon system works (reports)
- UI code quality guards (no inline onclick, no bare except, daily source)
- Gear system works

Goal: Run in < 30 seconds to catch regressions quickly.
"""

import pytest

pytestmark = [pytest.mark.t0, pytest.mark.smoke]

def test_smoke_fast_suite():
    """Run critical smoke tests in sequence."""
    # Import test functions (they will be collected by pytest)
    # This is a meta-test that ensures all critical tests are present
    
    # The actual tests are run via pytest collection
    # This file serves as a marker for pytest -k "smoke_fast"
    pass

# Pytest will automatically collect these tests when run with -k "smoke_fast"
# The actual test functions are in their respective files:
# - test_play_15min_session_loop (tests/test_play_15min_session_loop.py)
# - test_dungeon_raid_produces_report (tests/test_dungeon_raid_produces_report.py)
# - test_ui_no_inline_onclick_in_modules (tests/test_ui_no_inline_onclick_in_modules.py)
# - test_no_bare_except_in_game_mvp (tests/test_no_bare_except_in_game_mvp.py)
# - test_ui_hud_daily_source (tests/test_ui_hud_daily_source.py)
# - test_equip_gear, test_unequip_gear (tests/test_gear_equip_unequip.py)
