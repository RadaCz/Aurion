"""Git revision availability helpers for history-dependent tests.

Some guards compare a file against a specific historical commit. After a repo
history import/replace, that commit may no longer resolve. These helpers let a
test protect its invariant WHERE the commit exists, and skip with a precise
reason where it does not — never silently pass.
"""

from __future__ import annotations

import subprocess
from pathlib import Path


def git_rev_exists(rev: str, cwd: Path) -> bool:
    """Return True iff `rev` resolves to a commit object in the repo at `cwd`."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"],
            cwd=str(cwd), capture_output=True, text=True,
        )
        return proc.returncode == 0 and bool(proc.stdout.strip())
    except (OSError, ValueError):
        return False
