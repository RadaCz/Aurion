"""Guard against indented imports of json and Path in game_api/service.py.

Indented imports break scope and cause UnboundLocalError when used before
the import statement is reached. Only top-level imports or aliased imports
(json_module, PathLib) are allowed.
"""

from __future__ import annotations

import pytest
pytestmark = [pytest.mark.api]

import re
from pathlib import Path

def test_no_indented_imports_json_path():
    """Verify that service.py has no indented imports of json or Path."""
    repo_root = Path(__file__).resolve().parents[1]
    service_path = repo_root / "clients" / "game_api" / "service.py"
    
    assert service_path.exists(), f"service.py not found at {service_path}"
    
    content = service_path.read_text(encoding="utf-8")
    lines = content.splitlines()
    
    violations = []
    
    # Pattern 1: indented "import json" (not aliased)
    pattern1 = re.compile(r"^\s+import json\b")
    # Pattern 2: indented "from pathlib import Path" (not aliased)
    pattern2 = re.compile(r"^\s+from pathlib import Path\b")
    
    for i, line in enumerate(lines, 1):
        # Check for indented import json (but allow aliased like "import json as json_module")
        if pattern1.match(line) and " as " not in line:
            violations.append(f"Line {i}: indented 'import json' (use top-level import or alias)")
        
        # Check for indented from pathlib import Path (but allow aliased like "from pathlib import Path as PathLib")
        if pattern2.match(line) and " as " not in line:
            violations.append(f"Line {i}: indented 'from pathlib import Path' (use top-level import or alias)")
    
    if violations:
        msg = "Found indented imports of json/Path in service.py:\n" + "\n".join(violations)
        msg += "\n\nThese cause UnboundLocalError. Use top-level imports or aliased imports (json_module, PathLib)."
        pytest.fail(msg)
    
    # Verify that top-level imports exist
    has_json_import = False
    has_path_import = False
    for line in lines[:50]:  # Check first 50 lines for top-level imports
        if re.match(r"^import json\b", line):
            has_json_import = True
        if re.match(r"^from pathlib import Path\b", line):
            has_path_import = True
    
    assert has_json_import, "service.py should have top-level 'import json'"
    assert has_path_import, "service.py should have top-level 'from pathlib import Path'"
