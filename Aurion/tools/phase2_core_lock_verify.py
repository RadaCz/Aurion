"""Phase 2: CORE_LOCK verification tool.

Runs all core lock tests and reports violations.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure repo root on path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import subprocess


def main() -> int:
    """Run core lock verification tests."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_core_lock.py", "tests/test_forbidden_patterns.py"],
        cwd=ROOT,
    )
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
