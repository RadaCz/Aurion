"""KROK 134: Guard test - no bare except: in game/mvp/*.py.

This test prevents regression of bare except clauses in game/mvp code.
Bare except: catches all exceptions including SystemExit and KeyboardInterrupt,
which can hide critical errors and make debugging difficult.
"""

import pytest
import re
from pathlib import Path


def test_no_bare_except_in_game_mvp():
    """Fail if any game/mvp file contains bare except: clauses."""
    repo_root = Path(__file__).parent.parent
    mvp_dir = repo_root / "game" / "mvp"
    
    if not mvp_dir.exists():
        pytest.skip(f"game/mvp directory not found: {mvp_dir}")
    
    violations = []
    
    # Pattern to match bare except: (whitespace, except:, optional whitespace, newline or comment)
    bare_except_pattern = re.compile(r'^\s*except:\s*(?:$|#)', re.MULTILINE)
    
    for py_file in mvp_dir.glob("*.py"):
        try:
            content = py_file.read_text(encoding="utf-8")
            matches = bare_except_pattern.finditer(content)
            for match in matches:
                # Get line number
                line_num = content[:match.start()].count("\n") + 1
                # Get line content (first 80 chars)
                lines = content.split("\n")
                if line_num <= len(lines):
                    line_content = lines[line_num - 1].strip()[:80]
                    violations.append((py_file.name, line_num, line_content))
        except (OSError, UnicodeDecodeError) as e:
            pytest.fail(f"Failed to read {py_file}: {e}")
    
    if violations:
        msg = "Found bare except: clauses in game/mvp/*.py:\n"
        for filename, line_num, snippet in violations:
            msg += f"  {filename}:{line_num} - {snippet}\n"
        msg += "\nUse explicit exception types: except (OSError, ValueError, ...):"
        pytest.fail(msg)
