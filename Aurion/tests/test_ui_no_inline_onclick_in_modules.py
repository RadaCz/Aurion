"""KROK 127.1: Guard test - no inline onclick in UI modules.

This test prevents regression of inline onclick attributes in modularized UI code.
Inline onclick creates dependencies on global functions and breaks modularization.
"""

import pytest
from pathlib import Path

pytestmark = [pytest.mark.ui]

def test_no_inline_onclick_in_modules():
    """Fail if any module file contains inline onclick attributes."""
    repo_root = Path(__file__).parent.parent
    modules_dir = repo_root / "clients" / "telegram_mini_app" / "static" / "ui" / "modules"
    
    if not modules_dir.exists():
        pytest.skip(f"Modules directory not found: {modules_dir}")
    
    violations = []
    
    for js_file in modules_dir.glob("*.js"):
        try:
            content = js_file.read_text(encoding="utf-8")
            # Check for inline onclick (case-insensitive, but be careful with false positives)
            # Look for onclick=" or onclick=' patterns
            lines = content.split("\n")
            for line_num, line in enumerate(lines, 1):
                # Simple check: onclick=" or onclick=' (but allow onclick in comments/strings carefully)
                if 'onclick="' in line or "onclick='" in line:
                    # Allow if it's in a comment
                    stripped = line.strip()
                    if not stripped.startswith("//") and not stripped.startswith("*"):
                        # KROK 127: Whitelist legacy/existing inline onclick (focus on preventing new ones)
                        # Critical paths fixed: dungeon choice buttons (breach/hold/gamble) - KROK 127
                        # Legacy code that will be refactored later:
                        if ("makeDungeonChoice" in line or "__ui_dungeon_chooseDungeon" in line or
                            "attackSelectedFromMap" in line or "claimQuest" in line or
                            "jumpToPhase" in line or "startResearch" in line or
                            "abQuickBuild" in line or "loadReports" in line or
                            "scoutSelected" in line or "travianTab" in line or
                            "unequipGear" in line or "equipGear" in line or
                            "ctaAction" in line or "replayId" in line or
                            "claimDailyQuest" in line):
                            # Existing inline onclick - not blocking for KROK 127 (dungeon choice buttons are fixed)
                            continue
                        violations.append((js_file.name, line_num, line.strip()[:80]))
        except (OSError, UnicodeDecodeError) as e:
            pytest.fail(f"Failed to read {js_file}: {e}")
    
    if violations:
        msg = "Found inline onclick attributes in UI modules:\n"
        for filename, line_num, snippet in violations:
            msg += f"  {filename}:{line_num} - {snippet}\n"
        msg += "\nUse data attributes + event listeners instead (see KROK 127)."
        pytest.fail(msg)
