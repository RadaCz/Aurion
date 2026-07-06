from __future__ import annotations

import re
from pathlib import Path


def test_repo_root_contract_v1() -> None:
    """Hard gate against "vykuchaná ryba" (partial repo snapshots) and wrapper-root zips.

    Requirements:
      - core top-level directories must exist in repo root
      - no wrapper directory like aurion_v230/ that would contain the real repo root
    """

    repo_root = Path(__file__).resolve().parents[1]

    required = (
        repo_root / "tools",
        repo_root / "tests",
        repo_root / "clients",
        repo_root / "game",
        repo_root / "aurion",
    )
    for p in required:
        assert p.exists() and p.is_dir(), f"missing required top-level dir: {p.name}"

    # Wrapper-root detection: forbid directories like aurion_v230/, aurion_v223/ at top-level.
    wrapper_re = re.compile(r"^aurion_v\d+($|_)")
    for child in repo_root.iterdir():
        if child.is_dir() and wrapper_re.match(child.name):
            raise AssertionError(f"unexpected wrapper directory at repo root: {child.name}")
