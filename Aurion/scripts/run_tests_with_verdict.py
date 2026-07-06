"""Test runner with explicit PASS/FAIL verdict.

Purpose
-------
Enforce explicit verdict output for all test runs. This is required for
autonomous system operation - tests must end with a clear PASS/FAIL state.

Usage
-----
    python scripts/run_tests_with_verdict.py [pytest args...]

Output
------
Always prints to stderr:
    VERDICT: PASS
or
    VERDICT: FAIL - <reason>

Exit code: 0 for PASS, non-zero for FAIL
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> int:
    """Run pytest and output explicit verdict."""
    repo_root = Path(__file__).resolve().parents[1]
    
    # Run pytest with all passed arguments
    cmd = [sys.executable, "-m", "pytest"] + sys.argv[1:]
    
    try:
        result = subprocess.run(
            cmd,
            cwd=str(repo_root),
            capture_output=False,  # Let pytest output go to stdout/stderr
        )
        
        exit_code = result.returncode
        
        # Explicit verdict (always printed to stderr for CI/automation)
        if exit_code == 0:
            print("VERDICT: PASS", file=sys.stderr)
            return 0
        else:
            print(f"VERDICT: FAIL - pytest exited with code {exit_code}", file=sys.stderr)
            return exit_code
            
    except KeyboardInterrupt:
        print("VERDICT: FAIL - interrupted by user", file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
        print(f"VERDICT: FAIL - test runner exception: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
