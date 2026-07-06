"""aurion.tools.work_root_resolver

Deterministic work-root resolution.

Aurion Core enforces a hard invariant: persistent writes must NOT occur inside
the repo root (code/docs only). The core AuditLog will hard-fail if its workdir
is under the repo.

This helper keeps UX simple on Windows: callers may pass a convenient path like
"work_root" from the repo directory, and we will deterministically relocate it
to a sibling directory outside the repo.

Rules
-----
* If the requested work_root is outside the repo, use it as-is.
* If it is inside the repo, relocate to: <repo_parent>/_aurion_work_root
* No timestamps / UUIDs. The relocated path is deterministic from repo path.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from aurion_core.repo_guard import assert_path_not_in_repo


_DEFAULT_SIBLING_NAME: Final[str] = "_aurion_work_root"


def resolve_work_root(work_root: Path) -> Path:
    """Return a work_root path guaranteed to be outside the repo root."""

    # repo/Aurion_RELEASE_V98_DEBT_FREE/aurion/tools/work_root_resolver.py
    # -> repo root = parents[2]
    repo_root = Path(__file__).resolve().parents[2].resolve()

    requested = Path(work_root).expanduser()
    # Make deterministic absolute path: resolve relative to current working dir.
    requested_abs = (Path.cwd() / requested).resolve() if not requested.is_absolute() else requested.resolve()

    try:
        # Fast path: outside repo.
        assert_path_not_in_repo(requested_abs)
        return requested_abs
    except RuntimeError:
        # Relocate deterministically to a sibling directory.
        relocated = (repo_root.parent / _DEFAULT_SIBLING_NAME).resolve()
        # Ensure the relocated root itself is outside the repo (must be, by construction).
        assert_path_not_in_repo(relocated)
        relocated.mkdir(parents=True, exist_ok=True)
        return relocated
