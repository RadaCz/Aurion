from __future__ import annotations

"""Path write policy for Aurion.

This module is OPS/truth boundary hardening.

Reality:
  - In development and CI we do write artifacts inside the repo root
    (e.g. game_work_blackout/, .artifacts/, ops/).
  - What must never happen is writing into code/doc roots (aurion_core/, game/, studio/,
    clients/, tools/, tests/, docs/, scripts/, data/) because that creates silent drift
    and breaks reproducibility.

Policy:
  - If a path resolves inside repo root, it is only writable if it is under an allowed
    artifact top-level directory.
  - Otherwise: hard fail.
"""

from pathlib import Path
from typing import Iterable, Sequence


def repo_root() -> Path:
    # aurion_core/path_policy.py -> aurion_core/ -> repo root
    return Path(__file__).resolve().parents[1].resolve()


# Repo top-level directories that are code/docs and must never be written to.
PROTECTED_REPO_TOPLEVEL: set[str] = {
    "aurion_core",
    "game",
    "studio",
    "aurion",
    "clients",
    "tools",
    "tests",
    "docs",
    "scripts",
    "data",
}


# Repo top-level directories that are allowed artifact/write roots.
# Keep this list small and explicit.
ALLOWED_REPO_WRITE_TOPLEVEL: set[str] = {
    ".artifacts",
    "ops",
    "reports",
    "artifacts",
    "tmp",
    "game_work_blackout",
    "game_work",
    "exports",
    "backups",
}


def _first_component_inside_repo(p: Path, *, repo: Path) -> str | None:
    try:
        rel = p.relative_to(repo)
    except ValueError:
        return None
    parts = rel.parts
    if len(parts) == 0:
        return ""  # repo root itself
    return str(parts[0])


def assert_repo_write_allowed(
    path: Path,
    *,
    extra_allowed_toplevel: Sequence[str] = (),
) -> Path:
    """Hard fail if the path is inside repo root but not under an allowed artifact dir."""
    p = Path(path).expanduser().resolve()
    repo = repo_root()
    first = _first_component_inside_repo(p, repo=repo)
    if first is None:
        return p

    allowed = set(ALLOWED_REPO_WRITE_TOPLEVEL)
    allowed.update(str(x) for x in extra_allowed_toplevel)

    # Writing to the repo root itself is forbidden.
    if first == "":
        raise RuntimeError(f"Refusing to write to repo root: {p}")

    if first in PROTECTED_REPO_TOPLEVEL:
        raise RuntimeError(f"Refusing to write inside protected repo tree '{first}': {p}")

    if first not in allowed:
        raise RuntimeError(
            f"Refusing to write inside repo to unknown top-level '{first}': {p}. "
            f"Allowed: {sorted(allowed)}"
        )
    return p


def guard_repo_write(
    path: Path,
    *,
    extra_allowed_toplevel: Sequence[str] = (),
) -> Path:
    """Convenience wrapper used by ops/tools.

    This must be called BEFORE creating parent directories.
    """
    return assert_repo_write_allowed(path, extra_allowed_toplevel=extra_allowed_toplevel)
