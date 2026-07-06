"""Minimal config for the locked organism build.

Provides only what the integrated patch utilities need.
"""

from __future__ import annotations

import os
from pathlib import Path


def _repo_root() -> Path:
    # aurion/config.py -> aurion/ -> repo root
    return Path(__file__).resolve().parents[1]


def _data_root() -> Path:
    """Resolve Aurion data root.

    LOCK DISCIPLINE: default must NOT point inside the repo.

    - If AURION_DATA_DIR is set, use it.
    - Otherwise, default to a user-local directory (portable, deterministic).
    """
    env = os.environ.get("AURION_DATA_DIR")
    if env:
        p = Path(env).expanduser().resolve()
        repo = _repo_root().resolve()
        # Hard fail if someone points DATA_ROOT inside the repo (LOCK discipline).
        try:
            p.relative_to(repo)
            raise RuntimeError(f"AURION_DATA_DIR must be outside repo root: {p}")
        except ValueError:
            pass
        return p

    # Default outside repo to avoid accidental repo writes.
    return (Path.home() / ".aurion" / "aurion_data").expanduser().resolve()


def data_root() -> Path:
    """Resolve data root dynamically from the current environment."""
    return _data_root()


def patch_registry_path() -> Path:
    return data_root() / "patches" / "patch_registry.json"


def patch_manifest_path() -> Path:
    return data_root() / "patches" / "patch_manifest.json"


def __getattr__(name: str):
    # Back-compat for modules doing `from aurion.config import DATA_ROOT, ...`.
    if name == "DATA_ROOT":
        return data_root()
    if name == "PATCH_REGISTRY_PATH":
        return patch_registry_path()
    if name == "PATCH_MANIFEST_PATH":
        return patch_manifest_path()
    raise AttributeError(name)
