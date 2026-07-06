"""aurion.tools.run_test_profile_cli

CLI to run curated pytest profiles.

Usage:
    python -m aurion.tools.run_test_profile_cli core_smoke
    python -m aurion.tools.run_test_profile_cli core_full
    python -m aurion.tools.run_test_profile_cli all
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List

from aurion.tools.test_profile_runner import list_profiles, run_profiles


def main(argv: List[str]) -> int:
    if len(argv) != 2:
        known = ", ".join(list_profiles())
        print(f"Usage: python -m aurion.tools.run_test_profile_cli <profile>. Known: {known}")
        return 2

    profile = argv[1].strip()
    repo_root = Path(__file__).resolve().parents[2]
    ok, results = run_profiles(repo_root=repo_root, profile_names=[profile])
    for r in results:
        print(f"{r.name}: returncode={r.returncode}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
