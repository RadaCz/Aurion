"""Service.py Guard (Wave 4).

Static audit of clients/game_api/service.py structure integrity.
"""

from __future__ import annotations

import sys
from pathlib import Path


def audit_service_py(repo_root: Path) -> tuple[bool, list[str]]:
    """Audit service.py structure.
    
    Returns:
        (is_ok, list_of_issues)
    """
    service_py = repo_root / "clients" / "game_api" / "service.py"
    
    if not service_py.exists():
        return False, ["service.py not found"]
    
    issues = []
    
    try:
        content = service_py.read_text(encoding="utf-8")
        lines = content.splitlines()
        
        # 1. Count try/except ratio
        try_count = sum(1 for line in lines if line.strip().startswith("try:"))
        except_count = sum(1 for line in lines if line.strip().startswith("except"))
        
        if except_count > 0 and try_count == 0:
            issues.append("except blocks without any try blocks")
        elif except_count > try_count * 2:
            issues.append(f"suspicious try/except ratio: {try_count} try, {except_count} except")
        
        # 2. Detect except without try (indent heuristics)
        try_stack = []  # List of (indent_level, line_num)
        
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            
            indent = len(line) - len(line.lstrip())
            
            if stripped.startswith("try:"):
                try_stack.append((indent, i))
            elif stripped.startswith("except"):
                # Find matching try
                found = False
                for j in range(len(try_stack) - 1, -1, -1):
                    try_indent, try_line = try_stack[j]
                    if try_indent == indent:
                        found = True
                        # Keep try in stack (multiple except allowed)
                        break
                
                if not found:
                    issues.append(f"except without matching try at line {i}")
        
        # 3. Detect tab characters
        for i, line in enumerate(lines, 1):
            if "\t" in line:
                issues.append(f"tab character found at line {i}")
        
        # 4. Check for broad except
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("except Exception:") and not stripped.startswith("#"):
                issues.append(f"broad 'except Exception:' at line {i}")
            elif stripped == "except:" and not stripped.startswith("#"):
                issues.append(f"bare 'except:' at line {i}")
        
        return len(issues) == 0, issues
    
    except (OSError, UnicodeDecodeError) as e:
        return False, [f"audit exception: {type(e).__name__}: {e}"]


def main() -> int:
    """CLI entry point."""
    repo_root = Path(__file__).resolve().parents[1]
    
    is_ok, issues = audit_service_py(repo_root)
    
    if is_ok:
        print("VERDICT: PASS")
        return 0
    else:
        print("VERDICT: FAIL - service.py structure issues")
        for issue in issues:
            print(f"  - {issue}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
