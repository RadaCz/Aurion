from __future__ import annotations

from pathlib import Path


def _repo_root() -> Path:
    # aurion_core/repo_guard.py -> aurion_core/ -> repo root
    return Path(__file__).resolve().parents[1].resolve()


def assert_path_not_in_repo(path: Path) -> Path:
    """Hard fail if the path is inside the repo root (including the root).

    LOCK DISCIPLINE: repo = code/docs only. Persistent writes must go elsewhere.
    """
    p = Path(path).expanduser().resolve()
    repo = _repo_root()
    try:
        rel = p.relative_to(repo)
    except ValueError:
        return p

    # Allow a dedicated workspace directory inside the repo for developer convenience.
    # This is still "not code" and can be safely deleted/archived.
    if rel.parts and rel.parts[0] in {"_aurion_work_root"}:
        return p

    raise RuntimeError(f"Refusing to write inside repo root: {p}")
