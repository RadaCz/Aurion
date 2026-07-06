"""Guard against try blocks without catch/finally in UI modules.

Try blocks without catch or finally cause SyntaxError in JavaScript.
This test ensures all try blocks have proper error handling in all UI modules.
"""

from __future__ import annotations

import pytest
pytestmark = [pytest.mark.ui]

import re
from pathlib import Path

def _check_file_for_try_without_catch(file_path: Path, module_name: str) -> list[str]:
    """Check a single JS file for try blocks without catch/finally."""
    if not file_path.exists():
        return [f"{module_name}: file not found at {file_path}"]
    
    content = file_path.read_text(encoding="utf-8")
    lines = content.splitlines()
    
    violations = []
    
    for i, line in enumerate(lines, 1):
        # Look for try { that might not have catch
        # Skip if try-catch is on same line (e.g., "try { ... } catch(e) {}")
        if re.search(r'^\s*try\s*\{', line) and not re.search(r'catch\s*\(|catch\s*\{|finally\s*\{', line):
            # Check if catch/finally is on same line (handle one-liners)
            if re.search(r'catch\s*\(|catch\s*\{|finally\s*\{', line):
                continue  # Has catch/finally on same line
            
            # Look ahead for catch or finally within reasonable distance (200 lines)
            found_catch_or_finally = False
            brace_count = 0
            for j in range(i, min(i + 200, len(lines))):
                # Count braces to track nesting
                brace_count += lines[j].count('{') - lines[j].count('}')
                # Check for catch with or without parameter: catch(e) or catch { or catch(e) {}
                if re.search(r'catch\s*\(|catch\s*\{|finally\s*\{', lines[j]):
                    # Make sure we're closing the try block (brace count should be balanced or close)
                    if brace_count <= 1:
                        found_catch_or_finally = True
                        break
                # If brace count goes negative, we've closed too many - stop looking
                if brace_count < 0:
                    break
            
            if not found_catch_or_finally and i < len(lines) - 10:
                # Check if this is inside a string or comment (simple heuristic)
                if '//' not in line and '"' not in line and "'" not in line:
                    violations.append(f"Line {i}: try block without catch/finally found: {line.strip()[:60]}")
    
    return violations

def test_no_try_without_catch_in_ui_modules():
    """Verify that all UI modules have no try blocks without catch or finally."""
    repo_root = Path(__file__).resolve().parents[1]
    ui_dir = repo_root / "clients" / "telegram_mini_app" / "static" / "ui"
    
    modules = [
        ("ui_core_impl.js", ui_dir / "ui_core_impl.js"),
        ("ui_boot.js", ui_dir / "modules" / "ui_boot.js"),
        ("ui_map.js", ui_dir / "modules" / "ui_map.js"),
        ("ui_village.js", ui_dir / "modules" / "ui_village.js"),
        ("ui_quests.js", ui_dir / "modules" / "ui_quests.js"),
        ("ui_pvp.js", ui_dir / "modules" / "ui_pvp.js"),
    ]
    
    all_violations = []
    
    for module_name, file_path in modules:
        violations = _check_file_for_try_without_catch(file_path, module_name)
        if violations:
            all_violations.append(f"\n{module_name}:")
            all_violations.extend(violations)
    
    if all_violations:
        msg = "Found try blocks without catch/finally in UI modules:\n" + "\n".join(all_violations[:20])
        msg += "\n\nAll try blocks must have catch or finally. Use: try { ... } catch (e) { ... }"
        pytest.fail(msg)
